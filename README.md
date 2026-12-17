<p align="center">
  <img src="assets/hero.png" alt="pixcheck: visual parity checks for AI agents" width="100%">
</p>

**Visual parity checks for AI agents.** Give an agent a reference image (or video) and the thing it built. These six skills tell it exactly what is different, where, and by how much, so it can fix its work instead of guessing.

| Skill | Question it answers |
|-------|---------------------|
| [**pixcheck**](skills/pixcheck/SKILL.md) | Which pixels differ? Every pixel compared, a green/yellow/red map and hotspots |
| [**layoutcheck**](skills/layoutcheck/SKILL.md) | What moved? Every element's position and size, missing and extra elements, broken alignment |
| [**huecheck**](skills/huecheck/SKILL.md) | Which colours changed? Element fills and text colours, palette and overall cast, in Delta E with hex values |
| [**brightnesscheck**](skills/brightnesscheck/SKILL.md) | Brighter or darker? Lightness by region, exposure, contrast, black and white points |
| [**contrastcheck**](skills/contrastcheck/SKILL.md) | Still readable? WCAG contrast of every text and icon, compared with the reference |
| [**vidcheck**](skills/vidcheck/SKILL.md) | Does the video match? Frame by frame, with start offset, time ranges and format checks |

Every tool works the same way:

| | |
|---|---|
| 🟩 **green** | exactly identical |
| 🟨 **yellow** | close, but not the same |
| 🟥 **red** | different, missing or extra |

They print where each problem is (pixel boxes, element IDs, timestamps), write an annotated image, exit `0` on a pass, `1` on differences and `2` on errors, and give a full report with `--json`. Each one is an [Agent Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview).

## One reference, six questions

The same candidate, with a recoloured button, a darker banner, a moved card, a missing badge and faded text, through each tool:

<p align="center">
  <img src="assets/demo-family.png" alt="The example reference and candidate, and the map and output of pixcheck, layoutcheck, huecheck, brightnesscheck and contrastcheck" width="100%">
</p>

pixcheck shows *that* 1.2% of pixels are red. The others say *why*: the card moved 12 px down (layoutcheck), the button is `#5B4FE0` instead of `#4F46E5` (huecheck), the banner is 4 L* darker (brightnesscheck), and the body text dropped from 9.37:1 to 2.15:1 contrast (contrastcheck). contrastcheck also found a real problem in the reference itself: white on the green badge is 2.54:1, which fails WCAG AA.

And for video, the candidate starts 3 frames late, loses the ball for 5 frames, and turns it orange at 2 seconds:

<p align="center">
  <img src="assets/demo-video.png" alt="vidcheck timeline, worst frame and output" width="100%">
</p>

## For AI agents

Point your agent at this repo and say:

> Use these skills to compare the reference with your work: https://github.com/KaliforniaGator/pixcheck

Each skill's `SKILL.md` in [`skills/`](skills) says when to use it and how to read the results.

## Install

One command installs all six skills into `~/.claude/skills/`, sets up Pillow, and self-tests each one. You only need Python 3.8+ (and ffmpeg for vidcheck on video files).

**macOS / Linux / Windows (Git Bash or WSL)**

```bash
curl -fsSL https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.sh | bash
```

**Windows (PowerShell)**

```powershell
irm https://raw.githubusercontent.com/KaliforniaGator/pixcheck/main/install.ps1 | iex
```

| install.sh | install.ps1 | Effect |
|------------|-------------|--------|
| `--only pixcheck,layoutcheck` | `-Only pixcheck,layoutcheck` | Install only some skills |
| `--project` | `-Project` | Install into `./.claude/skills` (this project only) |
| `--dir PATH` | `-Dir PATH` | Install into another skills folder |
| `--uninstall` | `-Uninstall` | Remove the skills |

Pass options through the one-liner with `| bash -s -- --only huecheck`. Run the same command again to update; installs of pixcheck 1.0 are upgraded in place.

If your Python refuses `pip install` (Homebrew, Debian and Ubuntu do), the installer puts Pillow in one private `.venv` shared by the skills, and every script finds it automatically.

## For humans

```bash
pip install pillow
python skills/pixcheck/scripts/pixcheck.py reference.png candidate.png --sheet
python skills/layoutcheck/scripts/layoutcheck.py reference.png candidate.png --sheet
python skills/huecheck/scripts/huecheck.py reference.png candidate.png
python skills/brightnesscheck/scripts/brightnesscheck.py reference.png candidate.png
python skills/contrastcheck/scripts/contrastcheck.py candidate.png --ref reference.png
python skills/contrastcheck/scripts/contrastcheck.py --pair "#777777" "#FFFFFF"
python skills/vidcheck/scripts/vidcheck.py reference.mp4 candidate.mp4
```

Try them on `examples/` (the images and videos above; `python examples/make_examples.py` rebuilds them). Run the tests with `python tests/run_tests.py`.

### pixcheck: pixels

For each pixel, the largest absolute difference across R, G, B and A (0–255): `0` is green, `1` to the tolerance (default 32) is yellow, above it is red. Pixels that exist in only one image are red. Outputs a diff map, an optional side-by-side sheet and overlay, hotspot cells and the red area's bounding box. A pricing card rebuilt by an agent, before and after fixing what pixcheck found:

<p align="center">
  <img src="assets/demo-compare.png" alt="Reference, the agent's build, the pixcheck diff map, the overlay view and the console output" width="100%">
</p>
<p align="center">
  <img src="assets/demo-loop.png" alt="Pass 1 at 89.33% exact, pass 2 at 100% exact" width="100%">
</p>

### layoutcheck: boxes

Finds elements automatically: anything that stands out from its background, with parts closer than 8 px merged so a line of text is one element. Cards, buttons and panels are searched again for what's inside them. Elements are paired by position, size and look. Green = same box to the pixel, yellow = off by up to 2 px, red = moved, resized, missing or extra. An element that moved with its container is judged inside the container, so one moved card is one finding. Also reports whole-page shifts and edges that were aligned and no longer are.

### huecheck: colours

CIEDE2000 Delta E (under 1 is invisible, about 2 is noticeable). Green = same hex, yellow = within Delta E 2, red = further. Checks each paired element's fill and text/icon colour, the reference's flat palette colours (present, replaced or missing) and new colours, the background, and the overall cast (warmer, cooler, less saturated). Each change is described in words: "lighter by 2.3 L*, less saturated".

### brightnesscheck: light

CIE L* (perceived lightness) on a proportional grid. Green = under 0.5 L* apart, yellow = up to 2, red = more. Joins red cells into regions ("x 50-1150, y 101-355: darker by 4.0 L*") and compares exposure, contrast, black and white points, and clipping, so it can tell a global exposure change from a local one.

### contrastcheck: readability

The WCAG 2 contrast ratio of every text and icon's colour against what's behind it. Green = meets AA (4.5:1, or 3:1 for large text), yellow = meets it only as large text, red = fails. With `--ref`, also red when the candidate lost a WCAG level the reference met. `--level AAA` for 7:1. `--pair FG BG` checks colours without an image.

### vidcheck: video

Reads anything ffmpeg can (MP4, MOV, WebM...) and animated GIF, APNG and WebP without it. Compares format (resolution, frame rate, duration, frame count, audio), finds a late or early start, then compares every frame pixel by pixel. Reports time ranges of different frames, the first difference, a timeline image and the worst frames side by side.

## How the family fits together

Start with pixcheck: if it says `IDENTICAL`, you're done. If not, the red areas say where to look, and the other tools say what kind of difference it is. All six are deterministic: the same images always give the same answer, with no AI judgment inside.

## License

MIT
