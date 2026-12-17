---
name: contrastcheck
description: Measure the WCAG contrast ratio of every text and icon in an image, and compare it with a reference. Finds elements automatically, measures ink colour against the colour behind it, and grades against WCAG AA or AAA. Green = passes, yellow = passes only if the text is large (or contrast changed but still passes), red = fails, or lost a WCAG level the reference met. Also checks hex colour pairs directly. Use it for any UI, slide, chart or graphic with text, especially after changing colours or themes.
---

# contrastcheck

`scripts/contrastcheck.py` checks readability. It needs Python 3.8+ and Pillow (the installer sets it up).

The contrast ratio is WCAG 2's: from 1:1 (same colour) to 21:1 (black on white). Requirements:

| Level | Normal text | Large text (about 24 px+, or 19 px+ bold) | UI components |
|-------|-------------|-------------------------------------------|---------------|
| AA (default) | 4.5:1 | 3:1 | 3:1 |
| AAA | 7:1 | 4.5:1 | |

| Colour | Meaning |
|--------|---------|
| Green | Meets the requirement |
| Yellow | Meets it only as large text: check whether the text is really large. With `--ref`: contrast changed but still meets the same levels |
| Red | Fails even as large text. With `--ref`: lost a WCAG level the reference met |

## Workflow

1. Capture your output (and have the reference, if there is one).
2. Run:
   ```bash
   python scripts/contrastcheck.py candidate.png --ref reference.png
   python scripts/contrastcheck.py screenshot.png                 # audit only
   python scripts/contrastcheck.py --pair "#777777" "#FFFFFF"      # colour pairs, no image
   ```
   Paths are relative to this skill's folder; use the absolute path to the script when working elsewhere.
3. Fix every red: darken the text or lighten the background (or the reverse) until it meets the requirement. Use `--pair` to test a new colour before changing the design.
4. For yellow: confirm the text is large; otherwise treat it as red.
5. If the reference itself fails ("same colours as the reference"), tell the user instead of silently changing their design.
6. Re-run and report the verdict as printed.

## Options

| Flag | Effect |
|------|--------|
| `--ref PATH` | Compare with a reference |
| `--pair FG BG` | Check colour pairs (repeatable), no image |
| `--level AA|AAA` | Requirement level (default AA) |
| `--large-text-px N` | Elements at least this tall count as large text (default 24) |
| `--include-shapes` | Also check filled shapes (buttons, badges) against their background, 3:1 |
| `--gap N` | Element detection: merge parts closer than N px (default 8) |
| `-o PATH`, `--top N`, `--show-green` | Map path / findings to list / also list passing elements |
| `--allow-similar` | Pass (exit 0) when nothing is red |
| `--json` | Full report |

Verdicts: `PASSES` (exit 0), `REVIEW` (no red; exit 1, or 0 with `--allow-similar`), `FAILS` (exit 1). Exit 2 = error.

## Limits

- Text size is estimated from the element's height, so large/normal can be wrong: yellow means check.
- Text on gradients or photos is measured against the most common colour of the area, which may not be the colour right behind the text.
- A screenshot only shows one state: check hover, focus and disabled states separately.
