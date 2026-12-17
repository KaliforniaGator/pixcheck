#!/usr/bin/env python3
"""
contrastcheck - measure the contrast of every text and icon in an image (WCAG 2 ratio), and compare it with a reference.

Each element is found automatically; its ink colour (text or icon) is measured against the colour it sits on.

    GREEN   meets the WCAG requirement (AA: 4.5:1 for normal text, 3:1 for large text)
    YELLOW  meets it only if the text is large (3:1 to 4.5:1), or, with a reference, contrast changed but still passes
    RED     fails (under 3:1), or, with a reference, the candidate lost a WCAG level the reference met

With --level AAA the requirements are 7:1 and 4.5:1. Text size is estimated from the element's height
(--large-text-px), so yellow means: check whether this text is really large.

Usage:
    python contrastcheck.py screenshot.png                       # audit one image
    python contrastcheck.py candidate.png --ref reference.png    # audit and compare with the reference
    python contrastcheck.py --pair "#777777" "#FFFFFF"            # check colour pairs, no image

Exit codes: 0 = pass, 1 = problems found, 2 = error.   Requires: Pillow
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixkit as K  # noqa: E402
from PIL import ImageDraw  # noqa: E402

__version__ = "1.0.0"

LEVELS = {"AA": (4.5, 3.0), "AAA": (7.0, 4.5)}


def wcag_levels(ratio, large):
    """Which WCAG levels this pair meets, for text of this size."""
    out = []
    if ratio >= (3.0 if large else 4.5):
        out.append("AA")
    if ratio >= (4.5 if large else 7.0):
        out.append("AAA")
    return out


def audit(ratio, level, large):
    normal_req, large_req = LEVELS[level]
    if ratio >= (large_req if large else normal_req):
        return K.GREEN
    if ratio >= large_req:
        return K.YELLOW  # passes only as large text
    return K.RED


def measure(img, elems, large_px):
    """Contrast pairs for leaf elements: ink on fill, and filled shapes against what they sit on."""
    out = []
    for idx, e in enumerate(elems):
        if e["children"]:
            continue
        box = e["box"]
        fill, ink, share = K.element_colours(img, box, e["fill"])
        h = box[3] - box[1]
        if ink is not None and share >= 0.03:
            out.append({"idx": idx, "box": list(box), "fg": ink, "bg": fill, "kind": "text/icon", "large": h >= large_px})
        elif fill != e["bg"]:
            out.append({"idx": idx, "box": list(box), "fg": fill, "bg": e["bg"], "kind": "shape", "large": True})
    for m in out:
        m["ratio"] = round(K.contrast_ratio(m["fg"], m["bg"]), 2)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="contrastcheck", description="WCAG contrast of every text and icon, optionally compared with a reference.")
    ap.add_argument("image", nargs="?", help="the image to check (your output)")
    ap.add_argument("--ref", help="reference image: also compare each element's contrast with it")
    ap.add_argument("--pair", nargs=2, action="append", metavar=("FG", "BG"), help="check a colour pair instead (repeatable)")
    ap.add_argument("--level", choices=("AA", "AAA"), default="AA", help="WCAG level to require (default AA)")
    ap.add_argument("--large-text-px", type=int, default=24, help="elements at least this tall count as large text (default 24)")
    ap.add_argument("--include-shapes", action="store_true", help="also judge filled shapes (buttons, badges) against their background (3:1, WCAG 1.4.11)")
    ap.add_argument("--gap", type=int, default=8, help="element detection: merge parts closer than this (px, default 8)")
    ap.add_argument("-o", "--output", help="contrast map path (default <image>.contrast.png)")
    ap.add_argument("--top", type=int, default=25, help="how many findings to list (default 25)")
    ap.add_argument("--show-green", action="store_true", help="also list elements that pass")
    ap.add_argument("--allow-similar", action="store_true", help="pass (exit 0) when nothing is red")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    ap.add_argument("--version", action="version", version=f"contrastcheck {__version__}")
    a = ap.parse_args(argv)

    if a.pair:
        rows, worst = [], K.GREEN
        for fg, bg in a.pair:
            try:
                f, b = K.parse_hex(fg), K.parse_hex(bg)
            except ValueError as e:
                sys.stderr.write(f"contrastcheck: error: {e}\n")
                return 2
            r = K.contrast_ratio(f, b)
            st = audit(r, a.level, False)
            rows.append({"fg": K.hexs(f), "bg": K.hexs(b), "ratio": round(r, 2), "status": st,
                         "normal_text": wcag_levels(r, False), "large_text": wcag_levels(r, True)})
            worst = min(worst, st, key=lambda s: K.ORDER[s])
        passed = worst == K.GREEN or (worst == K.YELLOW and a.allow_similar)
        if a.json:
            print(json.dumps({"pass": passed, "level": a.level, "pairs": rows}, indent=2))
        else:
            for r in rows:
                print(f"[{r['status']:<6}] {r['fg']} on {r['bg']}: {r['ratio']}:1   normal text: {'/'.join(r['normal_text']) or 'fails AA'}"
                      f"   large text: {'/'.join(r['large_text']) or 'fails AA'}")
        return 0 if passed else 1
    if not a.image:
        ap.error("give an image, or --pair FG BG")

    try:
        img = K.load(a.image)
        ref = K.load(a.ref) if a.ref else None
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"contrastcheck: error: {e}\n")
        return 2
    ce, _ = K.detect_elements(img, gap=a.gap)
    cm = [m for m in measure(img, ce, a.large_text_px) if m["kind"] == "text/icon" or a.include_shapes]
    by_idx = {m["idx"]: m for m in cm}
    items = []
    ref_info = {}
    if ref is not None:
        re_, _ = K.detect_elements(ref, gap=a.gap)
        rm = {m["idx"]: m for m in measure(ref, re_, a.large_text_px)}
        pairs, _, _ = K.match_elements(re_, ref, ce, img)
        for i, j, _ in pairs:
            if i in rm and j in by_idx and rm[i]["kind"] == by_idx[j]["kind"]:
                ref_info[j] = rm[i]

    for m in cm:
        st = audit(m["ratio"], a.level, m["large"])
        lv = wcag_levels(m["ratio"], m["large"])
        need = LEVELS[a.level][1 if m["large"] else 0]
        if m["kind"] == "shape":
            need, st = 3.0, (K.GREEN if m["ratio"] >= 3.0 else K.RED)
        msg = f"{m['ratio']}:1 ({'meets ' + '/'.join(lv) if lv else 'fails AA'}; needs {need}:1 as {'large ' if m['large'] and m['kind'] != 'shape' else ''}{'text' if m['kind'] != 'shape' else 'UI component'})"
        it = {"status": st, "kind": m["kind"], "box": m["box"], "fg": K.hexs(m["fg"]), "bg": K.hexs(m["bg"]), "ratio": m["ratio"],
              "large": m["large"], "levels": lv, "change": msg, "elements": 1}
        r = ref_info.get(m["idx"])
        if r is not None:
            rlv = wcag_levels(r["ratio"], r["large"])
            it["reference"] = {"fg": K.hexs(r["fg"]), "bg": K.hexs(r["bg"]), "ratio": r["ratio"], "levels": rlv}
            if (r["fg"], r["bg"]) != (m["fg"], m["bg"]):
                lost = [x for x in rlv if x not in lv]
                cmp = K.RED if lost else (K.YELLOW if abs(r["ratio"] - m["ratio"]) >= 0.05 else K.GREEN)
                it["change"] += f"; reference {it['reference']['fg']} on {it['reference']['bg']} = {r['ratio']}:1" + (
                    f", lost {'/'.join(lost)}" if lost else "")
                if K.ORDER[cmp] < K.ORDER[it["status"]]:
                    it["status"] = cmp
            elif st != K.GREEN:
                it["change"] += "; same colours as the reference"
        items.append(it)

    # merge identical findings (every word of a paragraph)
    merged = {}
    for it in items:
        key = (it["fg"], it["bg"], it["status"], it["large"], it.get("reference", {}).get("ratio"))
        if key in merged:
            m_ = merged[key]
            m_["boxes"].append(it["box"])
            b, nb = m_["box"], it["box"]
            m_["box"] = [min(b[0], nb[0]), min(b[1], nb[1]), max(b[2], nb[2]), max(b[3], nb[3])]
            m_["elements"] += 1
        else:
            it["boxes"] = [it["box"]]
            merged[key] = it
    items = sorted(merged.values(), key=lambda it: (K.ORDER[it["status"]], it["ratio"]))
    counts = {s: sum(it["elements"] for it in items if it["status"] == s) for s in (K.GREEN, K.YELLOW, K.RED)}
    verdict = "FAILS" if counts[K.RED] else ("REVIEW" if counts[K.YELLOW] else "PASSES")
    passed = verdict == "PASSES" or (verdict == "REVIEW" and a.allow_similar)

    out = a.output or K.default_out(a.image, "contrast")
    mp = K.dim(img, 0.7)
    d = ImageDraw.Draw(mp)
    for it in sorted(items, key=lambda it: -K.ORDER[it["status"]]):
        for bx in it["boxes"]:
            d.rectangle(bx, outline=K.PAINT[it["status"]], width=3 if it["status"] != K.GREEN else 2)
            if it["status"] != K.GREEN:
                K.label(d, (bx[0], max(0, bx[1] - 18)), f"{it['ratio']}:1", K.PAINT[it["status"]], 12)
    try:
        mp.save(out)
    except OSError as e:
        sys.stderr.write(f"contrastcheck: error: could not write {out}: {e}\n")
        return 2

    shown = [it for it in items if a.show_green or it["status"] != K.GREEN]
    report = {"verdict": verdict, "pass": passed, "level": a.level, "elements_checked": sum(it["elements"] for it in items),
              "compared_with_reference": bool(ref), "counts": counts, "items": shown, "outputs": {"map": out}}
    if a.json:
        print(json.dumps(report, indent=2))
        return 0 if passed else 1
    print(f"contrastcheck {verdict}  ({'PASS' if passed else 'FAIL'})")
    print(f"  {report['elements_checked']} text/icon elements, WCAG {a.level}" + (", compared with the reference" if ref else ""))
    print(f"  green  {counts[K.GREEN]:>4}  meets {a.level}")
    print(f"  yellow {counts[K.YELLOW]:>4}  meets it only as large text" + (", or contrast changed but still passes" if ref else ""))
    print(f"  red    {counts[K.RED]:>4}  fails" + (", or lost a level the reference met" if ref else ""))
    for it in shown[: a.top]:
        b = it["box"]
        where = (f"{it['elements']} elements in " if it["elements"] > 1 else "") + f"{b[2] - b[0]}x{b[3] - b[1]} at ({b[0]},{b[1]})"
        print(f"    [{it['status']:<6}] {it['fg']} on {it['bg']}  {where}: {it['change']}")
    if len(shown) > a.top:
        print(f"    ... {len(shown) - a.top} more (use --top or --json)")
    print(f"  map: {out}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
