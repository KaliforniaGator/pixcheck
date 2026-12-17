#!/usr/bin/env bash
# pixcheck installer for macOS, Linux, and Windows (Git Bash / WSL).
# Native Windows PowerShell: use install.ps1 instead.
#
#   curl -fsSL https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.sh | bash -s -- --only pixcheck,layoutcheck
#   ./install.sh [--only LIST] [--dir PATH | --project] [--uninstall]
#
#   --only LIST   install only these skills (comma-separated):
#                 pixcheck, brightnesscheck, huecheck, layoutcheck, contrastcheck, vidcheck
#   --dir PATH    skills folder to install into (default ~/.claude/skills); each skill gets its own subfolder
#   --project     install into ./.claude/skills (this project only)
#   --uninstall   remove the skills
#
# Each skill is copied into its own folder. Pillow is installed if missing (into a private .venv when the system
# Python refuses pip installs), then every skill is self-tested. vidcheck also needs ffmpeg for video files.

set -euo pipefail

REPO="https://github.com/KaliforniaGator/pixcheck"
ZIP_URL="$REPO/archive/refs/heads/main.zip"
ALL="pixcheck brightnesscheck huecheck layoutcheck contrastcheck vidcheck"

say()  { printf '[pixcheck] %s\n' "$*"; }
fail() { printf '[pixcheck] ERROR: %s\n' "$*" >&2; exit 1; }

venv_py() { if [ -x "$1/.venv/bin/python" ]; then echo "$1/.venv/bin/python"; else echo "$1/.venv/Scripts/python.exe"; fi; }

# Everything runs inside main(), so a piped "curl | bash" download is complete before anything executes.
main() {
  local DEST="$HOME/.claude/skills" ONLY="$ALL" UNINSTALL=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --only)      [ $# -ge 2 ] || fail "--only needs a list"; ONLY="$(printf '%s' "$2" | tr ',' ' ')"; shift 2 ;;
      --dir)       [ $# -ge 2 ] || fail "--dir needs a path"; DEST="$2"; shift 2 ;;
      --project)   DEST="$PWD/.claude/skills"; shift ;;
      --uninstall) UNINSTALL=1; shift ;;
      -h|--help)   sed -n '2,18p' "$0" 2>/dev/null || true; exit 0 ;;
      *)           fail "unknown option: $1 (try --help)" ;;
    esac
  done
  case "$DEST" in "~"*) DEST="$HOME${DEST#\~}" ;; esac
  local s
  for s in $ONLY; do
    case " $ALL " in *" $s "*) ;; *) fail "unknown skill: $s (choose from: $ALL)" ;; esac
  done

  if [ "$UNINSTALL" = 1 ]; then
    for s in $ONLY; do
      [ -f "$DEST/$s/SKILL.md" ] || continue
      # keep the shared .venv if another skill of the family stays
      if [ -d "$DEST/$s/.venv" ]; then
        local other
        for other in $ALL; do
          case " $ONLY " in *" $other "*) continue ;; esac
          if [ -f "$DEST/$other/SKILL.md" ] && [ ! -e "$DEST/$other/.venv" ]; then
            mv "$DEST/$s/.venv" "$DEST/$other/.venv"; say "moved the shared .venv to $DEST/$other"; break
          fi
        done
      fi
      rm -rf "${DEST:?}/$s"; say "removed $DEST/$s"
    done
    exit 0
  fi

  # --- find Python 3.8+ -----------------------------------------------------
  local PY="" cand
  for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1 &&
       "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1; then
      PY="$cand"; break
    fi
  done
  [ -n "$PY" ] || fail "Python 3.8 or newer is required. Install it from https://www.python.org/downloads/ and run this again."
  say "using $("$PY" -c 'import sys; print(sys.executable)')"

  # --- get the files ----------------------------------------------------------
  local SRC="" HERE
  HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
  if [ -n "$HERE" ] && [ -f "$HERE/skills/pixcheck/SKILL.md" ]; then
    SRC="$HERE"   # running from a clone
  fi
  # TMP stays global: the EXIT trap that deletes it runs after main() returns.
  TMP="$(mktemp -d 2>/dev/null || mktemp -d -t pixcheck)"
  trap 'rm -rf "$TMP"' EXIT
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

  # --- copy the skills, keeping an existing shared .venv ----------------------
  mkdir -p "$DEST"
  local VENV_HOME="" t
  for t in $ALL; do
    if [ -d "$DEST/$t/.venv" ]; then VENV_HOME="$DEST/$t"; break; fi
  done
  for s in $ONLY; do
    [ -f "$SRC/skills/$s/SKILL.md" ] || fail "skill $s is missing from the download"
    if [ "$VENV_HOME" = "$DEST/$s" ]; then
      mv "$DEST/$s/.venv" "$TMP/venv-keep"
    fi
    rm -rf "${DEST:?}/$s"
    cp -R "$SRC/skills/$s" "$DEST/$s"
    if [ "$VENV_HOME" = "$DEST/$s" ]; then mv "$TMP/venv-keep" "$DEST/$s/.venv"; fi
  done
  say "copied: $ONLY"

  # --- Pillow -----------------------------------------------------------------
  has_pillow() { "$1" -c 'import PIL' >/dev/null 2>&1; }
  pip_pillow() { "$1" -m pip install --quiet --disable-pip-version-check pillow >/dev/null 2>&1; }
  local RUNPY="" first
  first="$(printf '%s\n' $ONLY | head -n 1)"
  if has_pillow "$PY"; then
    RUNPY="$PY"; say "Pillow already installed"
  elif [ -n "$VENV_HOME" ] && has_pillow "$(venv_py "$VENV_HOME")"; then
    RUNPY="$(venv_py "$VENV_HOME")"; say "Pillow found in the private .venv in $VENV_HOME"
  else
    say "installing Pillow"
    local IN_VENV
    IN_VENV="$("$PY" -c 'import sys; print(int(sys.prefix != getattr(sys, "base_prefix", sys.prefix)))')"
    if { [ "$IN_VENV" = 1 ] && pip_pillow "$PY"; } ||
       { [ "$IN_VENV" = 0 ] && "$PY" -m pip install --quiet --disable-pip-version-check --user pillow >/dev/null 2>&1; }; then
      has_pillow "$PY" || fail "Pillow installed but can't be imported"
      RUNPY="$PY"
    else
      # Homebrew, Debian/Ubuntu, etc. refuse system-wide pip installs: use one private venv for the family.
      VENV_HOME="$DEST/$first"
      say "this Python won't take pip installs; creating a private .venv in $VENV_HOME"
      "$PY" -m venv "$VENV_HOME/.venv" || fail "could not create a virtual environment (Debian/Ubuntu: sudo apt install python3-venv)"
      RUNPY="$(venv_py "$VENV_HOME")"
      pip_pillow "$RUNPY" && has_pillow "$RUNPY" || fail "could not install Pillow; try: \"$RUNPY\" -m pip install pillow"
    fi
  fi

  # --- self-test ----------------------------------------------------------------
  for s in $ONLY; do
    "$RUNPY" - "$DEST/$s/scripts/$s.py" "$s" <<'EOF' || fail "self-test failed for $s"
import os, subprocess, sys, tempfile
from PIL import Image, ImageDraw
script, name = sys.argv[1], sys.argv[2]
d = tempfile.mkdtemp()
a, b = os.path.join(d, "a.png"), os.path.join(d, "b.png")
im = Image.new("RGB", (64, 48), (250, 250, 250))
ImageDraw.Draw(im).rectangle((8, 8, 40, 30), fill=(30, 40, 200))
im.save(a); im.save(b)
if name == "vidcheck":
    a, b = os.path.join(d, "a.gif"), os.path.join(d, "b.gif")
    im.save(a, save_all=True, append_images=[im.copy()], duration=100); im.save(b, save_all=True, append_images=[im.copy()], duration=100)
args = [a, "--ref", b] if name == "contrastcheck" else [a, b]
sys.exit(subprocess.call([sys.executable, script] + args + ["-o", os.path.join(d, "o.png")], stdout=subprocess.DEVNULL))
EOF
    say "self-test passed: $s"
  done
  case " $ONLY " in *" vidcheck "*)
    command -v ffmpeg >/dev/null 2>&1 || say "note: vidcheck needs ffmpeg for video files (GIF/APNG/WebP work without it): https://ffmpeg.org/download.html" ;;
  esac

  cat <<EOF

  Ready: $ONLY
  Agents that load skills from $DEST pick them up in their next session.
  Run a tool directly with:  $PY "$DEST/<skill>/scripts/<skill>.py" --help
EOF
}

main "$@"
