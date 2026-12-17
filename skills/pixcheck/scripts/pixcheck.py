#!/usr/bin/env python3
"""
pixcheck - pixel-by-pixel visual comparison of a reference image and a candidate.

Every pixel of the candidate is compared to the same pixel of the reference
(all four RGBA channels) and painted onto a diff map:

    GREEN   exactly identical (every channel equal)
    YELLOW  similar: largest channel difference is 1..TOLERANCE
    RED     different: largest channel difference is above TOLERANCE,
            or the pixel exists in only one of the two images

Usage:
    python pixcheck.py reference.png candidate.png
    python pixcheck.py reference.png candidate.png -o diff.png --sheet --json

Exit codes: 0 = pass, 1 = differences found, 2 = error.
Requires: Pillow  (pip install pillow)
"""

from __future__ import annotations

import argparse
import json
import os
import sys

try:
    from PIL import Image, ImageChops, ImageDraw
except ImportError:  # pragma: no cover
    # The installer may have put Pillow in a private .venv next to scripts/; re-run with that Python.
    import subprocess
    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # the installer keeps one .venv for the whole family, in one of the sibling skill folders
    _roots = [_root] + [os.path.join(os.path.dirname(_root), n) for n in
                        ("brightnesscheck", "huecheck", "layoutcheck", "contrastcheck", "vidcheck")]
    for _py in [os.path.join(r, ".venv", p) for r in _roots for p in (os.path.join("bin", "python"), os.path.join("Scripts", "python.exe"))]:
        if os.path.isfile(_py) and not os.environ.get("PIXCHECK_REEXEC"):
            os.environ["PIXCHECK_REEXEC"] = "1"
            sys.exit(subprocess.call([_py, os.path.abspath(__file__)] + sys.argv[1:]))
    sys.stderr.write("pixcheck needs Pillow. Run the installer (install.sh / install.ps1) "
                     "or:  pip install pillow\n")
    sys.exit(2)

__version__ = "1.0.0"

GREEN = (0, 255, 0)
YELLOW = (255, 255, 0)
RED = (255, 0, 0)

EXACT, SIMILAR, DIFFERENT = 0, 1, 2


def load(path: str) -> Image.Image:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"file not found: {path}")
    img = Image.open(path)
    img.load()
    return img.convert("RGBA")


def channel_max_delta(a: Image.Image, b: Image.Image) -> Image.Image:
    """Per pixel, the largest absolute difference across R, G, B and A (0..255)."""
    diff = ImageChops.difference(a, b)
    r, g, bl, al = diff.split()
    return ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(bl, al))


def classify(ref: Image.Image, cand: Image.Image, tolerance: int):
    """Return (class map 'L' image of 0/1/2, delta histogram of the overlap, canvas size)."""
    W, H = max(ref.width, cand.width), max(ref.height, cand.height)
    ow, oh = min(ref.width, cand.width), min(ref.height, cand.height)

    delta = channel_max_delta(ref.crop((0, 0, ow, oh)), cand.crop((0, 0, ow, oh)))
    lut = [EXACT] + [SIMILAR] * tolerance + [DIFFERENT] * (255 - tolerance)
    overlap_cls = delta.point(lut)

    # Anything outside the shared area exists in only one image: DIFFERENT.
    cls = Image.new("L", (W, H), DIFFERENT)
    cls.paste(overlap_cls, (0, 0))
    return cls, delta.histogram(), (W, H)


def render_map(cls: Image.Image) -> Image.Image:
    palette = list(GREEN) + list(YELLOW) + list(RED) + [0, 0, 0] * 253
    p = cls.copy()
    p.putpalette(palette)
    return p.convert("RGB")


def render_overlay(diff_map: Image.Image, ref: Image.Image, strength: float = 0.55) -> Image.Image:
    """Diff colours blended over a greyscale copy of the reference, for context."""
    base = Image.new("RGB", diff_map.size, (0, 0, 0))
    base.paste(ref.convert("L").convert("RGB"), (0, 0))
    return Image.blend(base, diff_map, strength)


def render_sheet(ref: Image.Image, cand: Image.Image, diff_map: Image.Image, max_panel: int = 1200) -> Image.Image:
    """Reference | Candidate | Diff side by side, with labels."""
    panels = []
    for label, img in (("REFERENCE", ref), ("CANDIDATE", cand), ("DIFF", diff_map)):
        im = img.convert("RGBA")
        checker = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(checker, im).convert("RGB")
        scale = min(1.0, max_panel / max(im.width, im.height))
        if scale < 1.0:
            im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.NEAREST)
        panels.append((label, im))
    pad, header = 16, 28
    W = sum(p.width for _, p in panels) + pad * (len(panels) + 1)
    H = max(p.height for _, p in panels) + header + pad * 2
    sheet = Image.new("RGB", (W, H), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    x = pad
    for label, im in panels:
        draw.text((x, pad), label, fill=(230, 230, 230))
        sheet.paste(im, (x, pad + header))
        x += im.width + pad
    return sheet


def hotspots(cls: Image.Image, grid: int, top: int):
    """Split the canvas into grid x grid cells and rank the cells by red share."""
    W, H = cls.size
    cells = []
    for gy in range(grid):
        for gx in range(grid):
            x0, x1 = W * gx // grid, W * (gx + 1) // grid
            y0, y1 = H * gy // grid, H * (gy + 1) // grid
            if x1 <= x0 or y1 <= y0:
                continue
            h = cls.crop((x0, y0, x1, y1)).histogram()
            total = (x1 - x0) * (y1 - y0)
            red, yellow = h[DIFFERENT], h[SIMILAR]
            if red or yellow:
                cells.append({
                    "cell": [gx, gy],
                    "box": [x0, y0, x1, y1],
                    "red_pct": round(100 * red / total, 2),
                    "yellow_pct": round(100 * yellow / total, 2),
                })
    cells.sort(key=lambda c: (c["red_pct"], c["yellow_pct"]), reverse=True)
    return cells[:top]


def pct(n: int, total: int) -> float:
    return round(100 * n / total, 4) if total else 0.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="pixcheck",
        description="Pixel-by-pixel comparison: green = exact, yellow = similar, red = different.",
    )
    ap.add_argument("reference", help="the reference image (the target / source of truth)")
    ap.add_argument("candidate", help="the image being checked against the reference")
    ap.add_argument("-o", "--out", help="diff map output path (default: <candidate>.diff.png)")
    ap.add_argument("-t", "--tolerance", type=int, default=32,
                    help="largest per-channel difference (0-255) still counted as YELLOW/similar; "
                         "0 makes every non-identical pixel red (default: 32)")
    ap.add_argument("--resize", action="store_true",
                    help="if sizes differ, scale the candidate to the reference size before comparing "
                         "(useful for 2x/retina screenshots). Without it, pixels outside the shared area are red.")
    ap.add_argument("--overlay", action="store_true",
                    help="blend the diff colours over a greyscale reference instead of flat colours")
    ap.add_argument("--sheet", action="store_true",
                    help="also write <out>.sheet.png: reference | candidate | diff side by side")
    ap.add_argument("--grid", type=int, default=8, help="hotspot grid size, N x N cells (default: 8)")
    ap.add_argument("--top", type=int, default=10, help="how many hotspot cells to report (default: 10)")
    ap.add_argument("--allow-similar", action="store_true",
                    help="exit 0 when there is no red, even if some pixels are yellow")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    ap.add_argument("--version", action="version", version=f"pixcheck {__version__}")
    args = ap.parse_args(argv)

    if not 0 <= args.tolerance <= 255:
        ap.error("--tolerance must be between 0 and 255")
    if args.grid < 1:
        ap.error("--grid must be at least 1")

    try:
        ref = load(args.reference)
        cand = load(args.candidate)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"pixcheck: error: {e}\n")
        return 2

    ref_size, cand_size = ref.size, cand.size
    resized = False
    if args.resize and cand.size != ref.size:
        cand = cand.resize(ref.size, Image.LANCZOS)
        resized = True

    cls, delta_hist, canvas = classify(ref, cand, args.tolerance)
    counts = cls.histogram()
    total = canvas[0] * canvas[1]
    exact, similar, different = counts[EXACT], counts[SIMILAR], counts[DIFFERENT]
    overlap = sum(delta_hist)
    outside = total - overlap

    diff_map = render_map(cls)
    out_img = render_overlay(diff_map, ref) if args.overlay else diff_map
    out = args.out or (os.path.splitext(args.candidate)[0] + ".diff.png")
    out_img.save(out)

    sheet_path = None
    if args.sheet:
        sheet_path = os.path.splitext(out)[0] + ".sheet.png"
        render_sheet(ref, cand, diff_map).save(sheet_path)

    if different == 0 and similar == 0:
        verdict = "IDENTICAL"
    elif different == 0:
        verdict = "NEAR_MATCH"
    else:
        verdict = "DIFFERENT"
    passed = verdict == "IDENTICAL" or (verdict == "NEAR_MATCH" and args.allow_similar)

    max_delta = max((i for i, n in enumerate(delta_hist) if n), default=0)
    mean_delta = (sum(i * n for i, n in enumerate(delta_hist)) / overlap) if overlap else 0.0

    report = {
        "verdict": verdict,
        "pass": passed,
        "reference": {"path": args.reference, "size": list(ref_size)},
        "candidate": {"path": args.candidate, "size": list(cand_size), "resized_to_reference": resized},
        "size_match": ref_size == cand_size,
        "tolerance": args.tolerance,
        "pixels": {
            "total": total,
            "green_exact": exact,
            "yellow_similar": similar,
            "red_different": different,
            "red_outside_overlap": outside,
        },
        "percent": {
            "green": pct(exact, total),
            "yellow": pct(similar, total),
            "red": pct(different, total),
        },
        "channel_delta": {"max": max_delta, "mean": round(mean_delta, 4)},
        "bbox_red": list(cls.point(lambda v: 255 if v == DIFFERENT else 0).getbbox() or []) or None,
        "bbox_non_exact": list(cls.point(lambda v: 255 if v != EXACT else 0).getbbox() or []) or None,
        "hotspots": hotspots(cls, args.grid, args.top),
        "outputs": {"diff": out, "sheet": sheet_path},
    }

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        p = report["percent"]
        print(f"pixcheck {verdict}  ({'PASS' if passed else 'FAIL'})")
        print(f"  reference  {args.reference}  {ref_size[0]}x{ref_size[1]}")
        print(f"  candidate  {args.candidate}  {cand_size[0]}x{cand_size[1]}"
              + ("  (resized to reference)" if resized else ""))
        if ref_size != cand_size and not resized:
            print(f"  WARNING: sizes differ; {outside} pixels outside the shared area counted as red. "
                  f"Use --resize if the candidate is just a scaled copy (e.g. a 2x screenshot).")
        print(f"  green  {exact:>12,}  {p['green']:>8.4f}%  exact")
        band = f"delta 1-{args.tolerance}" if args.tolerance else "off at tolerance 0"
        print(f"  yellow {similar:>12,}  {p['yellow']:>8.4f}%  similar ({band})")
        print(f"  red    {different:>12,}  {p['red']:>8.4f}%  different")
        print(f"  channel delta: max {max_delta}, mean {mean_delta:.4f}")
        if report["bbox_red"]:
            print(f"  red region bbox (x0,y0,x1,y1): {tuple(report['bbox_red'])}")
        if report["hotspots"]:
            print(f"  hotspots ({args.grid}x{args.grid} grid, worst first):")
            for c in report["hotspots"]:
                print(f"    cell {tuple(c['cell'])} box {tuple(c['box'])}: "
                      f"red {c['red_pct']}%, yellow {c['yellow_pct']}%")
        print(f"  diff map: {out}")
        if sheet_path:
            print(f"  sheet:    {sheet_path}")

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
