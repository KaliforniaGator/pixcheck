#!/usr/bin/env python3
"""
layoutcheck - compare the layout of a candidate image with a reference: every element's position and size.

Elements are found automatically: anything that stands out from its background (text lines, buttons, cards, icons,
images). Filled containers are searched again for the elements inside them. Each reference element is paired with
the candidate element that best matches it in position, size and look:

    GREEN   same position and size, to the pixel
    YELLOW  off by at most the tolerance (default 2 px)
    RED     moved or resized by more than that, missing from the candidate, or extra in the candidate

An element that moved together with its container is judged by its position inside the container, so one moved card
is one finding, not one per word. It also reports a whole-page shift, and edges that were aligned in the reference
but are no longer aligned.

Usage:
    python layoutcheck.py reference.png candidate.png
    python layoutcheck.py reference.png candidate.png --sheet --json

Exit codes: 0 = pass, 1 = differences found, 2 = error.   Requires: Pillow
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixkit as K  # noqa: E402
from PIL import ImageDraw  # noqa: E402

__version__ = "1.0.0"


def describe(dx, dy, dw, dh):
    parts = []
    if dx:
        parts.append(f"{abs(dx)} px {'right' if dx > 0 else 'left'}")
    if dy:
        parts.append(f"{abs(dy)} px {'down' if dy > 0 else 'up'}")
    moved = ("moved " + " and ".join(parts)) if parts else ""
    size = []
    if dw:
        size.append(f"{abs(dw)} px {'wider' if dw > 0 else 'narrower'}")
    if dh:
        size.append(f"{abs(dh)} px {'taller' if dh > 0 else 'shorter'}")
    return ", ".join(x for x in (moved, " and ".join(size)) if x) or "same position and size"


def eid(i):
    return f"E{i + 1}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="layoutcheck", description="Compare element positions and sizes.")
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("-o", "--output", help="layout map path (default <candidate>.layout.png)")
    ap.add_argument("-t", "--tolerance", type=int, default=2, help="px offset still counted as yellow (default 2)")
    ap.add_argument("--gap", type=int, default=8, help="merge parts closer than this into one element (px, default 8; "
                                                       "raise it to treat whole text lines or groups as one element)")
    ap.add_argument("--threshold", type=int, default=8, help="how far a colour must differ from its background to count (0-255, default 8)")
    ap.add_argument("--min-size", type=int, default=3, help="ignore elements smaller than this in both directions (px, default 3)")
    ap.add_argument("--depth", type=int, default=3, help="how many levels of nested containers to search (default 3)")
    ap.add_argument("--ignore-offset", action="store_true", help="subtract a whole-page shift before judging elements")
    ap.add_argument("--sheet", action="store_true", help="also write the reference and candidate with their boxes side by side")
    ap.add_argument("--top", type=int, default=25, help="how many findings to list (default 25)")
    ap.add_argument("--show-green", action="store_true", help="also list elements that match exactly")
    ap.add_argument("--allow-similar", action="store_true", help="pass (exit 0) when nothing is red")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    ap.add_argument("--version", action="version", version=f"layoutcheck {__version__}")
    a = ap.parse_args(argv)

    try:
        ref, cand = K.load(a.reference), K.load(a.candidate)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"layoutcheck: error: {e}\n")
        return 2
    kw = dict(gap=a.gap, threshold=a.threshold, min_size=a.min_size, max_depth=a.depth)
    re_, _ = K.detect_elements(ref, **kw)
    ce, _ = K.detect_elements(cand, **kw)
    pairs, miss_r, miss_c = K.match_elements(re_, ref, ce, cand)
    sx, sy = ref.width / cand.width, ref.height / cand.height
    cbox = {j: [round(v) for v in K.scale_box(ce[j]["box"], sx, sy)] for j in range(len(ce))}
    ref_to_c = {i: j for i, j, _ in pairs}
    delta = {}
    for i, j, _ in pairs:
        rb, cb = re_[i]["box"], cbox[j]
        delta[i] = (cb[0] - rb[0], cb[1] - rb[1], (cb[2] - cb[0]) - (rb[2] - rb[0]), (cb[3] - cb[1]) - (rb[3] - rb[1]))

    notes = []
    off = (0, 0)
    if ref.size != cand.size:
        notes.append(f"sizes differ ({ref.width}x{ref.height} vs {cand.width}x{cand.height}); candidate positions are scaled to the reference")
    tops = [i for i in delta if re_[i]["depth"] == 0]
    if len(tops) >= 3:
        mdx = statistics.median(delta[i][0] for i in tops)
        mdy = statistics.median(delta[i][1] for i in tops)
        share = sum(1 for i in tops if (delta[i][0], delta[i][1]) == (mdx, mdy)) / len(tops)
        if (mdx or mdy) and share >= 0.5:
            off = (int(mdx), int(mdy))
            notes.append(f"the whole layout is shifted {describe(off[0], off[1], 0, 0)[6:]} ({share:.0%} of top-level elements)"
                         + ("; subtracted before judging elements" if a.ignore_offset else "; use --ignore-offset to judge elements relative to it"))

    items = []
    for i, j, _ in pairs:
        dx, dy, dw, dh = delta[i]
        rel = ""
        p = re_[i]["parent"]
        if p is not None and p in delta and ce[j]["parent"] == ref_to_c.get(p):
            pdx, pdy = delta[p][0], delta[p][1]
            if (pdx, pdy) != (0, 0):
                dx, dy = dx - pdx, dy - pdy
                rel = f" (inside {eid(p)}, which {describe(pdx, pdy, 0, 0)})"
        elif a.ignore_offset:
            dx, dy = dx - off[0], dy - off[1]
        worst = max(abs(dx), abs(dy), abs(dw), abs(dh))
        st = K.GREEN if worst == 0 else (K.YELLOW if worst <= a.tolerance else K.RED)
        items.append({"status": st, "id": eid(i), "kind": "matched", "box": list(re_[i]["box"]), "candidate_box": cbox[j],
                      "dx": dx, "dy": dy, "dw": dw, "dh": dh, "depth": re_[i]["depth"],
                      "change": describe(dx, dy, dw, dh) + rel})
    # a missing/extra container explains its children: report only the outermost
    miss_set, extra_set = set(miss_r), set(miss_c)
    for i in miss_r:
        if re_[i]["parent"] in miss_set:
            continue
        b = re_[i]["box"]
        items.append({"status": K.RED, "id": eid(i), "kind": "missing", "box": list(b), "candidate_box": None,
                      "depth": re_[i]["depth"], "change": f"missing from the candidate ({b[2] - b[0]}x{b[3] - b[1]} at {b[0]},{b[1]})"})
    for j in miss_c:
        if ce[j]["parent"] in extra_set:
            continue
        b = cbox[j]
        items.append({"status": K.RED, "id": f"C{j + 1}", "kind": "extra", "box": None, "candidate_box": b,
                      "depth": ce[j]["depth"], "change": f"extra in the candidate ({b[2] - b[0]}x{b[3] - b[1]} at {b[0]},{b[1]})"})

    # alignment: reference elements sharing an edge that the candidate no longer shares
    for edge, k_ in (("left", 0), ("top", 1), ("right", 2), ("bottom", 3)):
        groups = {}
        for i in delta:
            groups.setdefault((re_[i]["parent"], re_[i]["box"][k_]), []).append(i)
        for (_, pos), members in groups.items():
            if len(members) < 2:
                continue
            cpos = [cbox[ref_to_c[i]][k_] for i in members]
            if max(cpos) - min(cpos) > a.tolerance:
                ids = ", ".join(eid(i) for i in members[:6]) + ("..." if len(members) > 6 else "")
                items.append({"status": K.RED, "id": ids, "kind": "alignment", "box": None, "candidate_box": None,
                              "depth": re_[members[0]]["depth"],
                              "change": f"{edge} edges aligned at {pos} px in the reference, spread over {min(cpos)}-{max(cpos)} px in the candidate"})

    counts = {s: sum(1 for it in items if it["status"] == s) for s in (K.GREEN, K.YELLOW, K.RED)}
    verdict = "DIFFERENT" if counts[K.RED] else ("NEAR_MATCH" if counts[K.YELLOW] else "IDENTICAL")
    passed = verdict == "IDENTICAL" or (verdict == "NEAR_MATCH" and a.allow_similar)
    items.sort(key=lambda it: (K.ORDER[it["status"]], it["depth"], -max(abs(it.get("dx", 99)), abs(it.get("dy", 99)))))

    # ---- drawing
    out = a.output or K.default_out(a.candidate, "layout")
    m = K.dim(ref, 0.8)
    d = ImageDraw.Draw(m)
    for it in sorted(items, key=lambda it: -K.ORDER[it["status"]]):
        col = K.PAINT[it["status"]]
        if it["kind"] == "matched":
            d.rectangle(it["box"], outline=col, width=2 if it["status"] == K.GREEN else 3)
            if it["status"] != K.GREEN:
                cb = it["candidate_box"]
                d.rectangle(cb, outline=(200, 0, 160), width=2)
                d.line(((it["box"][0] + it["box"][2]) / 2, (it["box"][1] + it["box"][3]) / 2,
                        (cb[0] + cb[2]) / 2, (cb[1] + cb[3]) / 2), fill=(200, 0, 160), width=2)
                K.label(d, (it["box"][0], max(0, it["box"][1] - 18)), f"{it['id']} {it['change'].split(' (inside')[0]}", col, 12)
        elif it["kind"] == "missing":
            d.rectangle(it["box"], outline=col, width=3)
            K.label(d, (it["box"][0], max(0, it["box"][1] - 18)), f"{it['id']} missing", col, 12)
        elif it["kind"] == "extra":
            d.rectangle(it["candidate_box"], outline=(200, 0, 160), width=3)
            K.label(d, (it["candidate_box"][0], max(0, it["candidate_box"][1] - 18)), f"{it['id']} extra", col, 12)
    outputs = {"map": out}
    try:
        m.save(out)
        if a.sheet:
            cm = K.dim(cand, 0.8)
            dc = ImageDraw.Draw(cm)
            for i, j, _ in pairs:
                dc.rectangle(ce[j]["box"], outline=(0, 140, 255), width=2)
            for j in miss_c:
                dc.rectangle(ce[j]["box"], outline=(200, 0, 160), width=3)
            sp = os.path.splitext(out)[0] + ".sheet.png"
            K.side_by_side([m, cm], ["reference: green same, yellow/red changed (magenta = where it is now)",
                                     "candidate: blue matched, magenta extra"]).save(sp)
            outputs["sheet"] = sp
    except OSError as e:
        sys.stderr.write(f"layoutcheck: error: could not write {out}: {e}\n")
        return 2

    shown = [it for it in items if a.show_green or it["status"] != K.GREEN]
    report = {"verdict": verdict, "pass": passed, "tolerance_px": a.tolerance,
              "elements": {"reference": len(re_), "candidate": len(ce), "matched": len(pairs), "missing": len(miss_r), "extra": len(miss_c)},
              "page_offset": list(off), "counts": counts, "notes": notes, "items": shown, "outputs": outputs}
    if a.json:
        print(json.dumps(report, indent=2))
        return 0 if passed else 1
    print(f"layoutcheck {verdict}  ({'PASS' if passed else 'FAIL'})")
    print(f"  elements: {len(re_)} in reference, {len(ce)} in candidate, {len(pairs)} matched, "
          f"{len(miss_r)} missing, {len(miss_c)} extra")
    print(f"  green  {counts[K.GREEN]:>4}  same position and size")
    print(f"  yellow {counts[K.YELLOW]:>4}  off by <= {a.tolerance} px")
    print(f"  red    {counts[K.RED]:>4}  moved, resized, missing, extra or misaligned")
    for nt in notes:
        print(f"  note: {nt}")
    for it in shown[: a.top]:
        b = it["box"] or it["candidate_box"]
        loc = f"{b[2] - b[0]}x{b[3] - b[1]} at ({b[0]},{b[1]})" if b and it["kind"] == "matched" else ""
        print(f"    [{it['status']:<6}] {it['id']:<5} {loc + ': ' if loc else ''}{it['change']}")
    if len(shown) > a.top:
        print(f"    ... {len(shown) - a.top} more (use --top or --json)")
    print(f"  map: {out}" + (f"\n  sheet: {outputs['sheet']}" if "sheet" in outputs else ""))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
