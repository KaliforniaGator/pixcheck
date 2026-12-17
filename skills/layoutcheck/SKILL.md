---
name: layoutcheck
description: Compare the layout of your output with a reference image: every element's position and size, to the pixel. Finds elements automatically (text lines, buttons, cards, icons, images, including elements inside containers), pairs them, and reports what moved, resized, went missing or appeared, plus broken alignments and whole-page shifts. Green = same box, yellow = off by <= 2 px, red = moved/resized/missing/extra. Use it when building UI, slides or documents from a reference design or screenshot.
---

# layoutcheck

`scripts/layoutcheck.py` compares where things are. It needs Python 3.8+ and Pillow (the installer sets it up).

Elements are anything that stands out from its background, with parts closer than 8 px merged (so a line of text is one element). Filled containers (cards, buttons, panels) are searched again for the elements inside them, up to 3 levels. Each reference element is paired with the candidate element that best matches its position, size and look.

| Colour | Meaning |
|--------|---------|
| Green | Same position and size, to the pixel |
| Yellow | Off by at most the tolerance (default 2 px) |
| Red | Moved or resized by more, missing from the candidate, extra in the candidate, or edges that were aligned and no longer are |

An element that moved together with its container is judged by its position inside the container, so one moved card is one finding. A missing container is reported once, not once per child.

## Workflow

1. Capture your output at the reference's size and scale (for web pages: same viewport, device scale factor 1). Other sizes work; candidate positions are scaled to the reference.
2. Run:
   ```bash
   python scripts/layoutcheck.py reference.png candidate.png --sheet
   ```
   Paths are relative to this skill's folder; use the absolute path to the script when working elsewhere.
3. Read the findings: each gives the element ID, its box in the reference (`353x281 at (424,420)`) and the change (`moved 12 px down`, `8 px wider`, `missing`).
4. Open the map (`<candidate>.layout.png`): reference boxes in green/yellow/red, the candidate's position in magenta with a line from where it should be.
5. Fix the reds (largest containers first: children often follow), re-run, and report the verdict as printed.

## Options

| Flag | Effect |
|------|--------|
| `-t N` | px offset still counted as yellow (default 2) |
| `--gap N` | Merge parts closer than N px (default 8). Raise to group whole blocks; lower to split words |
| `--threshold N` | How different from the background a pixel must be (0-255, default 8) |
| `--depth N`, `--min-size N` | Nesting levels to search (default 3) / ignore smaller elements (default 3 px) |
| `--ignore-offset` | Subtract a whole-page shift, then judge elements relative to it |
| `--sheet`, `-o PATH` | Side-by-side sheet / map path |
| `--top N`, `--show-green` | How many findings to list / also list exact matches |
| `--allow-similar` | Pass (exit 0) when nothing is red |
| `--json` | Full report with every box |

Verdicts: `IDENTICAL` (exit 0), `NEAR_MATCH` (no red; exit 1, or 0 with `--allow-similar`), `DIFFERENT` (exit 1). Exit 2 = error.

## Limits

- Elements are found by colour, not by meaning: no OCR. Text that reflows into different lines shows up as missing and extra lines.
- Elements on gradients or photos are not separated from their background.
- Colour changes are not reported here (use huecheck); a colour change that brings an element's colour very close to its background can make it look missing.
