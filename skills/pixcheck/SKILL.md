---
name: pixcheck
description: Pixel-by-pixel visual comparison of a reference image against your own output (a screenshot of a UI you built, a rendered design, a generated image). Produces a diff map where green = exactly identical pixels, yellow = similar, red = different, plus numbers and hotspot locations. Use it whenever the user gives you a reference image and you need to verify, measure, or iterate on how closely your work matches it.
---

# pixcheck

`scripts/pixcheck.py` compares **every pixel** of a candidate image with the same pixel of a reference image (all four RGBA channels) and writes a diff map:

| Colour | Meaning |
|--------|---------|
| 🟩 **Green** | Exactly identical: every channel equal |
| 🟨 **Yellow** | Similar: largest channel difference is between 1 and the tolerance (default 32 of 255) |
| 🟥 **Red** | Different: above the tolerance, or the pixel exists in only one image |

## Setup (once)

Pillow is the only dependency; run the script with Python 3.8+. If `pixcheck.py` says Pillow is missing, run the installer in this folder (`bash install.sh`, or `.\install.ps1` in Windows PowerShell), or `pip install pillow`. When the system Python refuses pip installs, the installer creates a private `.venv` here, and `pixcheck.py` switches to it automatically.

## Workflow

1. **Get the reference.** The image the user gave you. Save it to disk if it only exists in the chat.
2. **Capture your work at the same size.** Screenshot the page or component, or export the render, at the reference's exact pixel dimensions. For a web page, set the viewport to the reference size and device scale factor to 1. Size mismatches are the most common cause of a sea of red.
3. **Compare:**
   ```bash
   python scripts/pixcheck.py reference.png candidate.png --sheet
   ```
   Paths are relative to this skill's folder; use the absolute path to `pixcheck.py` when working elsewhere.
4. **Read the result.** The console summary gives the verdict, percentages, the bounding box of the red area, and a ranked list of hotspot cells with pixel coordinates. **Open the diff map image (and the `.sheet.png`) and look at it**: the colours show *where* and *what shape* the problems are.
5. **Fix and repeat.** Work on the largest red hotspots first. Re-run until the verdict is acceptable. Report the final numbers to the user, and attach or mention the diff map.

## Options

| Flag | Effect |
|------|--------|
| `-o PATH` | Diff map path (default `<candidate>.diff.png`) |
| `-t N`, `--tolerance N` | Max channel difference (0–255) still counted as yellow. `0` = strict: anything not identical is red |
| `--resize` | Scale the candidate to the reference size first. Use for 2x/retina screenshots. Without it, sizes are compared as-is and non-overlapping pixels are red |
| `--overlay` | Paint the diff colours over a greyscale copy of the reference, so you can tell which element each red area belongs to |
| `--sheet` | Also write `<out>.sheet.png`: reference, candidate and diff side by side |
| `--grid N` / `--top K` | Hotspot grid size (default 8×8) and how many cells to list (default 10) |
| `--allow-similar` | Pass (exit 0) when there is no red, even if there is yellow |
| `--json` | Print the full report as JSON instead of text |

## Verdicts and exit codes

- `IDENTICAL`: 100% green. Exit 0.
- `NEAR_MATCH`: no red, some yellow (anti-aliasing, font smoothing, compression). Exit 1, or 0 with `--allow-similar`.
- `DIFFERENT`: some red. Exit 1.
- Exit 2 means an error (missing file, unreadable image).

## JSON report fields

`verdict`, `pass`, `size_match`, `pixels` (counts of green/yellow/red), `percent`, `channel_delta` (max and mean of the largest per-channel difference over the shared area), `bbox_red` and `bbox_non_exact` as `[x0, y0, x1, y1]`, `hotspots` (grid cells with `box` in pixels, `red_pct`, `yellow_pct`, worst first), `outputs`.

## Interpreting results

- **Red everywhere, or shifted copies of edges:** the images are offset or a different size. Check `size_match`, then the layout position of the top-left element.
- **Thin yellow outlines around text and shapes:** anti-aliasing or font rendering. Usually acceptable; use `--allow-similar`.
- **A solid red block:** a missing, extra, or wrongly coloured element. The hotspot `box` tells you where.
- **Large yellow areas:** a colour that is close but not exact. Sample the reference colour and match the hex value.
- **JPEG references** are never pixel-exact against PNG output, because of compression. Expect yellow; raise `--tolerance` if needed.
- Transparency counts: two pixels with the same colour but different alpha are not identical.

Don't claim a match the numbers don't support. Report the verdict and percentages as the script printed them.

## Related skills

pixcheck answers "are the pixels the same?". When they aren't, these say what kind of difference it is:

- **layoutcheck**: which elements moved, resized, went missing or appeared.
- **huecheck**: which colours changed, by how much (Delta E), with hex values.
- **brightnesscheck**: which areas are brighter or darker, and global exposure/contrast.
- **contrastcheck**: whether text is still readable (WCAG), compared with the reference.
- **vidcheck**: the same comparison for video and animations, frame by frame.
