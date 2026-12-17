#!/usr/bin/env python3
"""
brightnesscheck - compare the brightness (lightness) of a candidate image with a reference, region by region.

Lightness is CIE L* (0 = black, 100 = white), which follows how bright things look rather than raw pixel values.
The images are split into a grid (sizes may differ; the grid is proportional) and each cell's mean L* is compared:

    GREEN   same brightness (difference under 0.5 L*)
    YELLOW  slightly different (up to the tolerance, default 2 L*, about the smallest difference people notice)
    RED     visibly brighter or darker

It also reports the overall exposure, contrast, black and white points, clipping, and joins red cells into regions
("this area is 6.2 L* darker").

Usage:
    python brightnesscheck.py reference.png candidate.png
    python brightnesscheck.py reference.png candidate.png --grid 32 --sheet --json

Exit codes: 0 = pass, 1 = differences found, 2 = error.   Requires: Pillow
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixkit as K  # noqa: E402
from PIL import Image, ImageCms, ImageDraw  # noqa: E402

__version__ = "1.0.0"

_TRANSFORM = None


def lightness(img):
    """L* channel as an 'L' image scaled 0..255 (L* = value / 2.55)."""
    global _TRANSFORM
    if _TRANSFORM is None:
        _TRANSFORM = ImageCms.buildTransform(ImageCms.createProfile("sRGB"), ImageCms.createProfile("LAB"), "RGB", "LAB")
    return ImageCms.applyTransform(img, _TRANSFORM).getchannel(0)


def tone_stats(L):
    hist = L.histogram()
    n = sum(hist)
    mean = sum(i * c for i, c in enumerate(hist)) / n
    var = sum(c * (i - mean) ** 2 for i, c in enumerate(hist)) / n

    def pctl(p):
        acc, target = 0, p * n
        for i, c in enumerate(hist):
            acc += c
            if acc >= target:
                return i / 2.55
        return 100.0
    s = 1 / 2.55
    return {
        "mean_L": round(mean * s, 2), "contrast_std_L": round(var ** 0.5 * s, 2),
        "black_point_L": round(pctl(0.02), 1), "median_L": round(pctl(0.5), 1), "white_point_L": round(pctl(0.98), 1),
        "shadows_pct": round(100 * sum(hist[:64]) / n, 2), "midtones_pct": round(100 * sum(hist[64:192]) / n, 2),
        "highlights_pct": round(100 * sum(hist[192:]) / n, 2),
        "clipped_black_pct": round(100 * sum(hist[:3]) / n, 3), "clipped_white_pct": round(100 * sum(hist[253:]) / n, 3),
    }


def regions(status, dl, cols, rows):
    """Join neighbouring red cells (4-connected) into regions."""
    seen, out = set(), []
    for j in range(rows):
        for i in range(cols):
            if status[j][i] != K.RED or (i, j) in seen:
                continue
            stack, cells = [(i, j)], []
            seen.add((i, j))
            while stack:
                a, b = stack.pop()
                cells.append((a, b))
                for na, nb in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                    if 0 <= na < cols and 0 <= nb < rows and (na, nb) not in seen and status[nb][na] == K.RED \
                            and (dl[nb][na] > 0) == (dl[b][a] > 0):
                        seen.add((na, nb))
                        stack.append((na, nb))
            out.append(cells)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="brightnesscheck", description="Compare brightness (CIE L*) region by region.")
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("-o", "--output", help="brightness map path (default <candidate>.brightness.png)")
    ap.add_argument("-t", "--tolerance", type=float, default=2.0, help="L* difference still counted as yellow (default 2)")
    ap.add_argument("--grid", type=int, default=24, help="grid columns (rows follow the aspect ratio; default 24)")
    ap.add_argument("--sheet", action="store_true", help="also write reference | candidate | map side by side")
    ap.add_argument("--top", type=int, default=8, help="how many regions to list (default 8)")
    ap.add_argument("--allow-similar", action="store_true", help="pass (exit 0) when nothing is red")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    ap.add_argument("--version", action="version", version=f"brightnesscheck {__version__}")
    a = ap.parse_args(argv)

    try:
        ref, cand = K.load(a.reference), K.load(a.candidate)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"brightnesscheck: error: {e}\n")
        return 2
    Lr, Lc = lightness(ref), lightness(cand)
    sr, sc = tone_stats(Lr), tone_stats(Lc)
    cols, rows = K.grid_shape(ref, max(1, a.grid))

    gr = Lr.convert("F").resize((cols, rows), Image.BOX)
    gc = Lc.convert("F").resize((cols, rows), Image.BOX)

    dl = [[(gc.getpixel((i, j)) - gr.getpixel((i, j))) / 2.55 for i in range(cols)] for j in range(rows)]
    status = [[K.GREEN if abs(v) < 0.5 else (K.YELLOW if abs(v) <= a.tolerance else K.RED) for v in row] for row in dl]
    flat = [s for row in status for s in row]
    n = len(flat)
    counts = {s: flat.count(s) for s in (K.GREEN, K.YELLOW, K.RED)}

    regs = []
    for cells in regions(status, dl, cols, rows):
        boxes = [K.cell_box(i, j, cols, rows, ref.width, ref.height) for i, j in cells]
        box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
        mean = sum(dl[j][i] for i, j in cells) / len(cells)
        worst = max((dl[j][i] for i, j in cells), key=abs)
        regs.append({"box": list(box), "cells": len(cells), "area_pct": round(100 * len(cells) / n, 2),
                     "mean_delta_L": round(mean, 2), "worst_delta_L": round(worst, 2),
                     "direction": "brighter" if mean > 0 else "darker"})
    regs.sort(key=lambda r: -abs(r["mean_delta_L"]) * r["cells"])

    # global diagnosis
    notes = []
    dmean = sc["mean_L"] - sr["mean_L"]
    if abs(dmean) >= 0.5:
        notes.append(f"overall {'brighter' if dmean > 0 else 'darker'} by {abs(dmean):.1f} L*")
    if sr["contrast_std_L"] > 0 and abs(sc["contrast_std_L"] / sr["contrast_std_L"] - 1) >= 0.05:
        r = sc["contrast_std_L"] / sr["contrast_std_L"]
        notes.append(f"contrast {'higher' if r > 1 else 'lower'} ({(r - 1) * 100:+.0f}% tonal spread)")
    for k, label in (("black_point_L", "black point"), ("white_point_L", "white point")):
        if abs(sc[k] - sr[k]) >= 2:
            notes.append(f"{label} moved {sr[k]} -> {sc[k]} L*")
    for k, label in (("clipped_black_pct", "crushed blacks"), ("clipped_white_pct", "blown highlights")):
        if sc[k] - sr[k] >= 0.5:
            notes.append(f"more {label}: {sr[k]}% -> {sc[k]}% of pixels")
    if regs and counts[K.RED] / n < 0.6:
        notes.append("the change is local: see regions")
    elif counts[K.RED] / n >= 0.6:
        notes.append("the change covers most of the image: likely a global exposure/contrast/gamma difference")
    if ref.size != cand.size:
        notes.append(f"sizes differ ({ref.width}x{ref.height} vs {cand.width}x{cand.height}); compared on a proportional grid")

    verdict = "IDENTICAL" if counts[K.GREEN] == n else ("NEAR_MATCH" if counts[K.RED] == 0 else "DIFFERENT")
    passed = verdict == "IDENTICAL" or (verdict == "NEAR_MATCH" and a.allow_similar)

    # map
    out = a.output or K.default_out(a.candidate, "brightness")
    base = K.dim(ref)
    over = Image.new("RGBA", ref.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for j in range(rows):
        for i in range(cols):
            box = K.cell_box(i, j, cols, rows, ref.width, ref.height)
            d.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=K.PAINT[status[j][i]] + (95,), outline=(255, 255, 255, 90))
    m = Image.alpha_composite(base.convert("RGBA"), over).convert("RGB")
    dm = ImageDraw.Draw(m)
    for r in regs[: a.top]:
        dm.rectangle(r["box"], outline=(120, 0, 0), width=3)
        K.label(dm, (r["box"][0] + 6, r["box"][1] + 6), f"{r['mean_delta_L']:+.1f} L*", K.PAINT[K.RED], 14)
    try:
        m.save(out)
        outputs = {"map": out}
        if a.sheet:
            sp = os.path.splitext(out)[0] + ".sheet.png"
            K.side_by_side([ref, cand, m], ["reference", "candidate", "brightness map"]).save(sp)
            outputs["sheet"] = sp
    except OSError as e:
        sys.stderr.write(f"brightnesscheck: error: could not write {out}: {e}\n")
        return 2

    report = {"verdict": verdict, "pass": passed, "grid": [cols, rows],
              "cells": {"green": counts[K.GREEN], "yellow": counts[K.YELLOW], "red": counts[K.RED],
                        "green_pct": K.pct(counts[K.GREEN], n), "yellow_pct": K.pct(counts[K.YELLOW], n), "red_pct": K.pct(counts[K.RED], n)},
              "reference": sr, "candidate": sc, "mean_delta_L": round(dmean, 2), "notes": notes, "regions": regs[: a.top],
              "outputs": outputs}
    if a.json:
        print(json.dumps(report, indent=2))
        return 0 if passed else 1
    print(f"brightnesscheck {verdict}  ({'PASS' if passed else 'FAIL'})")
    print(f"  grid {cols}x{rows} cells, tolerance {a.tolerance} L*")
    print(f"  green  {counts[K.GREEN]:>5}  {K.pct(counts[K.GREEN], n):>8.2f}%  same brightness")
    print(f"  yellow {counts[K.YELLOW]:>5}  {K.pct(counts[K.YELLOW], n):>8.2f}%  slightly different (<= {a.tolerance} L*)")
    print(f"  red    {counts[K.RED]:>5}  {K.pct(counts[K.RED], n):>8.2f}%  visibly brighter or darker")
    print("                 reference  candidate")
    for k, lab in (("mean_L", "mean L*"), ("contrast_std_L", "contrast (std)"), ("black_point_L", "black point"),
                   ("white_point_L", "white point"), ("shadows_pct", "shadows %"), ("highlights_pct", "highlights %")):
        print(f"  {lab:<15}{sr[k]:>9}  {sc[k]:>9}")
    for nt in notes:
        print(f"  note: {nt}")
    for r in regs[: a.top]:
        b = r["box"]
        print(f"    [red   ] region x {b[0]}-{b[2]}, y {b[1]}-{b[3]} ({r['area_pct']}% of image): "
              f"{r['direction']} by {abs(r['mean_delta_L']):.1f} L* (worst cell {r['worst_delta_L']:+.1f})")
    print(f"  map: {out}" + (f"\n  sheet: {outputs['sheet']}" if "sheet" in outputs else ""))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
