#!/usr/bin/env bash
# pixcheck installer for macOS, Linux, and Windows (Git Bash / WSL).
# Native Windows PowerShell: use install.ps1 instead.
#
#   curl -fsSL https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.sh | bash -s -- --project
#   ./install.sh [--dir PATH | --project] [--uninstall]
#
#   --dir PATH    install into PATH instead of ~/.claude/skills/pixcheck
#   --project     install into ./.claude/skills/pixcheck (this project only)
#   --uninstall   remove pixcheck from the install folder
#
# Steps: copy pixcheck into the skills folder (or update it), make sure Pillow
# is available (falling back to a private .venv in the skill folder when the
# system Python refuses pip installs), then run a self-test.

set -euo pipefail

REPO="https://github.com/KaliforniaGator/pixcheck"
ZIP_URL="$REPO/archive/refs/heads/main.zip"
TARGET="$HOME/.claude/skills/pixcheck"
UNINSTALL=0

say()  { printf '[pixcheck] %s\n' "$*"; }
fail() { printf '[pixcheck] ERROR: %s\n' "$*" >&2; exit 1; }

# Everything runs inside main(), so a piped "curl | bash" download is complete before anything executes.
main() {
while [ $# -gt 0 ]; do
  case "$1" in
    --dir)       [ $# -ge 2 ] || fail "--dir needs a path"; TARGET="$2"; shift 2 ;;
    --project)   TARGET="$PWD/.claude/skills/pixcheck"; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help)   sed -n '2,16p' "$0" 2>/dev/null || true; exit 0 ;;
    *)           fail "unknown option: $1 (try --help)" ;;
  esac
done
case "$TARGET" in "~"*) TARGET="$HOME${TARGET#\~}" ;; esac

if [ "$UNINSTALL" = 1 ]; then
  [ -f "$TARGET/SKILL.md" ] || fail "no pixcheck install found at $TARGET"
  rm -rf "$TARGET"
  say "removed $TARGET"
  exit 0
fi

# --- find Python 3.8+ -------------------------------------------------------
PY=""
for cand in python3 python py; do
  if command -v "$cand" >/dev/null 2>&1 &&
     "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1; then
    PY="$cand"; break
  fi
done
[ -n "$PY" ] || fail "Python 3.8 or newer is required. Install it from https://www.python.org/downloads/ and run this again."
say "using $("$PY" -c 'import sys; print(sys.executable)')"

# --- get the files -----------------------------------------------------------
SRC=""
HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -n "$HERE" ] && [ -f "$HERE/SKILL.md" ] && [ -f "$HERE/scripts/pixcheck.py" ]; then
  SRC="$HERE"   # running from a clone
fi

TMP="$(mktemp -d 2>/dev/null || mktemp -d -t pixcheck)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$(dirname "$TARGET")"
if [ -n "$SRC" ] && [ "$(cd "$SRC" && pwd)" = "$(mkdir -p "$TARGET" && cd "$TARGET" && pwd)" ]; then
  say "running inside $TARGET; keeping files as they are"
elif [ -d "$TARGET/.git" ] && command -v git >/dev/null 2>&1; then
  say "updating the git checkout at $TARGET"
  git -C "$TARGET" pull --ff-only -q || fail "git pull failed in $TARGET; fix it there, or delete the folder and run this again"
else
  if [ -z "$SRC" ]; then
    say "downloading $REPO"
    if command -v git >/dev/null 2>&1 && git clone --depth 1 -q "$REPO" "$TMP/pixcheck" 2>/dev/null; then
      SRC="$TMP/pixcheck"
    else
      if command -v curl >/dev/null 2>&1; then curl -fsSL "$ZIP_URL" -o "$TMP/p.zip"
      elif command -v wget >/dev/null 2>&1; then wget -q "$ZIP_URL" -O "$TMP/p.zip"
      else fail "need git, curl or wget to download pixcheck"; fi
      "$PY" -m zipfile -e "$TMP/p.zip" "$TMP/x" || fail "could not unpack the download"
      SRC="$(find "$TMP/x" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
    fi
  fi
  mkdir -p "$TARGET"
  for item in "$SRC"/* "$SRC"/.gitignore; do
    [ -e "$item" ] || continue
    name="$(basename "$item")"
    case "$name" in .git|.venv|venv|assets|__pycache__|.DS_Store) continue ;; esac
    rm -rf "$TARGET/$name"
    cp -R "$item" "$TARGET/$name"
  done
  say "files installed to $TARGET"
fi

# --- Pillow -----------------------------------------------------------------
has_pillow() { "$1" -c 'import PIL' >/dev/null 2>&1; }
pip_pillow() { "$@" -m pip install --quiet --disable-pip-version-check pillow >/dev/null 2>&1; }

if [ -x "$TARGET/.venv/bin/python" ]; then VPY="$TARGET/.venv/bin/python"; else VPY="$TARGET/.venv/Scripts/python.exe"; fi

if has_pillow "$PY"; then
  RUNPY="$PY"; say "Pillow already installed"
elif [ -e "$VPY" ] && has_pillow "$VPY"; then
  RUNPY="$VPY"; say "Pillow found in pixcheck's private .venv"
else
  say "installing Pillow"
  IN_VENV="$("$PY" -c 'import sys; print(int(sys.prefix != getattr(sys, "base_prefix", sys.prefix)))')"
  if { [ "$IN_VENV" = 1 ] && pip_pillow "$PY"; } || { [ "$IN_VENV" = 0 ] && "$PY" -m pip install --quiet --disable-pip-version-check --user pillow >/dev/null 2>&1; }; then
    has_pillow "$PY" || fail "Pillow installed but can't be imported"
    RUNPY="$PY"
  else
    # Homebrew, Debian/Ubuntu, etc. refuse system-wide pip installs: use a private venv.
    say "this Python won't take pip installs; creating a private .venv in the skill folder"
    "$PY" -m venv "$TARGET/.venv" || fail "could not create a virtual environment (Debian/Ubuntu: sudo apt install python3-venv)"
    if [ -x "$TARGET/.venv/bin/python" ]; then VPY="$TARGET/.venv/bin/python"; else VPY="$TARGET/.venv/Scripts/python.exe"; fi
    pip_pillow "$VPY" && has_pillow "$VPY" || fail "could not install Pillow; try: \"$VPY\" -m pip install pillow"
    RUNPY="$VPY"
  fi
fi

# --- self-test --------------------------------------------------------------
"$RUNPY" - "$TARGET/scripts/pixcheck.py" <<'EOF' || fail "self-test failed: pixcheck did not run correctly"
import os, subprocess, sys, tempfile
from PIL import Image
d = tempfile.mkdtemp()
a, b = os.path.join(d, "a.png"), os.path.join(d, "b.png")
Image.new("RGB", (8, 8), (10, 20, 30)).save(a)
Image.new("RGB", (8, 8), (10, 20, 30)).save(b)
sys.exit(subprocess.call([sys.executable, sys.argv[1], a, b, "-o", os.path.join(d, "d.png")], stdout=subprocess.DEVNULL))
EOF
say "self-test passed"

cat <<EOF

  pixcheck is ready. Run it with:
    $PY "$TARGET/scripts/pixcheck.py" reference.png candidate.png --sheet

  Agents that load skills from this folder pick it up in their next session.
EOF
}

main "$@"
