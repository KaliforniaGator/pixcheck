---
name: huecheck
description: Compare the colours of your output with a reference image. Checks each element's fill and text/icon colour, the dominant palette, and the overall colour cast, using CIEDE2000 (Delta E). Green = exactly the same hex, yellow = close (Delta E <= 2), red = a different, missing or new colour. Gives hex values and plain-words changes ("lighter by 2.3 L*, less saturated"). Use it whenever you build UI, graphics or images that must match a reference's colours.
---

# huecheck

`scripts/huecheck.py` compares colours. It needs Python 3.8+ and Pillow (the installer sets it up).

Colour differences use CIEDE2000 (Delta E): under 1 is invisible, about 2 is the smallest difference people notice side by side, over 5 is clearly a different colour.

| Colour | Meaning |
|--------|---------|
| Green | Exactly the same colour (same hex) |
| Yellow | Close: Delta E up to the tolerance (default 2) |
| Red | A different colour, a reference colour missing from the candidate, or a new colour |

What it checks:
- **Elements:** elements are found automatically and paired between the two images. For each pair: its fill (buttons, cards, badges) and its ink (text, icons). Identical findings (every word of a paragraph) are merged into one.
- **Palette:** each flat dominant colour of the reference: present exactly, close, replaced, or missing. New flat colours in the candidate are red.
- **Background** colour.
- **Cast:** the overall shift: warmer/cooler, greener/more magenta, lighter/darker, more/less saturated.
- **Regions:** a grid map of mean-colour differences. Listed for photos (or with `--regions`); always drawn in the map.

## Workflow

1. Save the reference and capture your output at the same size (other sizes work; positions are scaled).
2. Run:
   ```bash
   python scripts/huecheck.py reference.png candidate.png --sheet
   ```
   Paths are relative to this skill's folder; use the absolute path to the script when working elsewhere.
3. Fix each red item: the report gives the reference hex and what you have. Use the reference hex exactly.
4. Look at yellow items: usually a rounded or approximated colour. Use the exact hex.
5. Re-run until the verdict is acceptable. Report the verdict and numbers as printed.

## Options

| Flag | Effect |
|------|--------|
| `-t N` | Delta E still counted as yellow (default 2) |
| `--colors N` | Palette size to compare (default 12) |
| `--grid N` / `--regions` | Region grid columns (default 24) / list grid regions for flat UI images too |
| `--gap N` | Element detection: merge parts closer than N px (default 8) |
| `--sheet`, `-o PATH` | Side-by-side sheet / map path (default `<candidate>.hue.png`) |
| `--top N`, `--show-green` | How many findings to list / also list exact matches |
| `--allow-similar` | Pass (exit 0) when nothing is red |
| `--json` | Full report |

Verdicts: `IDENTICAL` (exit 0), `NEAR_MATCH` (no red; exit 1, or 0 with `--allow-similar`), `DIFFERENT` (exit 1). Exit 2 = error.

## Limits

- An element that moved or disappeared has no pair, so its colour isn't compared (the report counts them; use layoutcheck).
- Gradients are judged through elements and regions, not the palette.
- Ink is the most common strong colour on an element; very thin text may read lighter than its CSS colour because of anti-aliasing.
