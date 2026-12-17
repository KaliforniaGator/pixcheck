<p align="center">
  <img src="assets/hero.png" alt="pixcheck: pixel-by-pixel visual comparison for AI agents" width="100%">
</p>

**Pixel-by-pixel visual comparison for AI agents.** Give it a reference image and the thing you built. It checks every single pixel and tells you exactly where they differ.

| | |
|---|---|
| 🟩 **green** | exactly identical |
| 🟨 **yellow** | similar, but not the same |
| 🟥 **red** | different |

pixcheck is packaged as an [Agent Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview), so coding, design or image agents can use it to check their own work against the reference a user provided.

## For AI agents

Point your agent at this repo and say:

> Use this skill to perform visual comparisons of the reference and your work: https://github.com/KaliforniaGator/pixcheck

The agent reads [`SKILL.md`](SKILL.md) for instructions.

## Install

One command installs the skill into `~/.claude/skills/pixcheck`, sets up Pillow, and runs a self-test. You only need Python 3.8+.

**macOS / Linux / Windows (Git Bash or WSL)**

```bash
curl -fsSL https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.sh | bash
```

**Windows (PowerShell)**

```powershell
irm https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.ps1 | iex
```

Options: `--project` (`-Project`) installs into `./.claude/skills/pixcheck` for the current project only, `--dir PATH` (`-Dir PATH`) installs anywhere else, and `--uninstall` (`-Uninstall`) removes it. Run the same command again to update.

```bash
curl -fsSL https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.sh | bash -s -- --project
```

If your Python refuses `pip install` (Homebrew, Debian and Ubuntu do), the installer puts Pillow in a private `.venv` inside the skill folder, and `pixcheck.py` uses it automatically.

## See it work

An agent rebuilt a pricing card from a reference image. pixcheck caught a heading shifted by 3 pixels, a price and button that were slightly the wrong colour, and a missing list item:

<p align="center">
  <img src="assets/demo-compare.png" alt="Reference, the agent's build, the pixcheck diff map, the overlay view and the console output" width="100%">
</p>

The agent fixed what the hotspots pointed to and ran pixcheck again:

<p align="center">
  <img src="assets/demo-loop.png" alt="Pass 1 at 89.33% exact, pass 2 at 100% exact" width="100%">
</p>

## For humans

```bash
pip install pillow
python scripts/pixcheck.py reference.png candidate.png --sheet
```

Outputs:
- `candidate.diff.png`: the green/yellow/red map, same size as the images
- `candidate.diff.sheet.png` (with `--sheet`): reference, candidate and diff side by side
- `--overlay` paints the colours over a greyscale copy of the reference, so you can see which element each problem belongs to
- `--json` prints a machine-readable report with percentages, bounding boxes and hotspots

See [`SKILL.md`](SKILL.md) for every option, the JSON report format, and how to read the results.

## How it works

For each pixel, pixcheck takes the largest absolute difference across the R, G, B and A channels (0–255):

- `0`: **green**. Bit-for-bit identical.
- `1` to tolerance (default `32`): **yellow**.
- above tolerance: **red**. Pixels that exist in only one image (size mismatch) are also red.

The comparison runs in Pillow's C code, so even 4K images take well under a second. Pillow is the only dependency.

Exit codes: `0` pass, `1` differences, `2` error. That makes it usable in CI and scripts.

## License

MIT
