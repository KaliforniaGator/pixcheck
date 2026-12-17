---
name: brightnesscheck
description: Compare the brightness of your output with a reference image, region by region. Measures lightness (CIE L*) on a grid and reports overall exposure, contrast, black/white points and clipping, plus which areas are brighter or darker and by how much. Green = same brightness, yellow = slightly different, red = visibly brighter or darker. Use it for photo edits, generated images, themes and renders, or whenever a result "looks too dark/washed out" next to the reference.
---

# brightnesscheck

`scripts/brightnesscheck.py` compares how bright two images are, area by area. It needs Python 3.8+ and Pillow (the installer sets it up).

Lightness is CIE L* (0 = black, 100 = white), which follows how bright things look. The images are split into a grid (24 columns by default, rows follow the aspect ratio; the two images may be different sizes):

| Colour | Cell's mean L* difference |
|--------|---------------------------|
| Green | under 0.5: same brightness |
| Yellow | up to the tolerance (default 2 L*, about the smallest difference people notice) |
| Red | more: visibly brighter or darker |

Neighbouring red cells are joined into regions: "x 50-1150, y 101-355: darker by 4.0 L*".

## Workflow

1. Save the reference and capture your output (same framing; sizes may differ).
2. Run:
   ```bash
   python scripts/brightnesscheck.py reference.png candidate.png --sheet
   ```
   Paths are relative to this skill's folder; use the absolute path to the script when working elsewhere.
3. Read the notes first:
   - "overall darker by 3.1 L*" with red everywhere: a global exposure difference. Adjust overall brightness.
   - "contrast lower (-15% tonal spread)": the tones are compressed. Adjust contrast or curves.
   - "black point moved", "more blown highlights": shadows lifted or crushed, highlights clipped.
   - "the change is local: see regions": fix the listed regions only.
4. Open the map (`<candidate>.brightness.png`): red and yellow cells over a faded copy of the reference, with each region's L* difference.
5. Fix and re-run until the verdict is acceptable. Report the verdict and numbers as printed.

## Options

| Flag | Effect |
|------|--------|
| `-t N` | L* difference still counted as yellow (default 2) |
| `--grid N` | Grid columns (default 24); more for finer detail |
| `--sheet` | Also write reference, candidate and map side by side |
| `-o PATH` | Map path |
| `--top N` | Regions to list (default 8) |
| `--allow-similar` | Pass (exit 0) when nothing is red |
| `--json` | Full report: tone statistics for both images, notes, regions with pixel boxes |

Verdicts: `IDENTICAL` (all cells green, exit 0), `NEAR_MATCH` (no red; exit 1, or 0 with `--allow-similar`), `DIFFERENT` (exit 1). Exit 2 = error.

## Limits

Brightness only: a colour change at the same lightness is invisible here (use huecheck); moved elements show up as local brightness changes (use layoutcheck to tell). For exact pixels use pixcheck.
