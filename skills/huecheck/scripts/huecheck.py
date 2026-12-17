#!/usr/bin/env python3
"""
huecheck - compare the colours of a candidate image with a reference: element by element, palette, and overall cast.

Colour differences are measured with CIEDE2000 (Delta E): under 1 is invisible, about 2 is the smallest difference
people notice side by side, over 5 is clearly a different colour.

    GREEN   exactly the same colour (same hex)
    YELLOW  close: Delta E up to the tolerance (default 2)
    RED     a different colour, or a colour that is missing / new

Checks:
  elements  each element found in both images (buttons, cards, text, icons): its fill colour and its ink (text/icon) colour
  palette   the reference's dominant colours, found exactly, approximately, or not at all in the candidate; new colours
  cast      the overall colour shift: warmer/cooler, more/less saturated, lighter/darker
  regions   a grid map of mean-colour differences (listed for photos, or with --regions)

Usage:
    python huecheck.py reference.png candidate.png
    python huecheck.py reference.png candidate.png --sheet --json

Exit codes: 0 = pass, 1 = differences found, 2 = error.   Requires: Pillow
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixkit as K  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

__version__ = "1.0.0"


def grade(c1, c2, tol):
    if tuple(c1) == tuple(c2):
        return K.GREEN, 0.0
    de = K.delta_e(K.rgb_to_lab(c1), K.rgb_to_lab(c2))
    return (K.YELLOW if de <= tol else K.RED), de


def where(box):
    return f"({box[0]},{box[1]}) {box[2] - box[0]}x{box[3] - box[1]}"


def exact_share(img):
    n = img.width * img.height
    cols = img.getcolors(min(n, 1 << 20))
    return ({rgb: c / n for c, rgb in cols} if cols else None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="huecheck", description="Compare colours: elements, palette, overall cast.")
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("-o", "--output", help="colour map path (default <candidate>.hue.png)")
    ap.add_argument("-t", "--tolerance", type=float, default=2.0, help="Delta E 2000 still counted as yellow (default 2)")
    ap.add_argument("--colors", type=int, default=12, help="palette size to compare (default 12)")
    ap.add_argument("--grid", type=int, default=24, help="grid columns for the region map (default 24)")
    ap.add_argument("--regions", action="store_true", help="list grid regions even for flat UI images")
    ap.add_argument("--gap", type=int, default=8, help="element detection: merge parts closer than this (px, default 8)")
    ap.add_argument("--sheet", action="store_true", help="also write reference | candidate | map side by side")
    ap.add_argument("--top", type=int, default=20, help="how many findings to list (default 20)")
    ap.add_argument("--show-green", action="store_true", help="also list exact matches")
    ap.add_argument("--allow-similar", action="store_true", help="pass (exit 0) when nothing is red")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    ap.add_argument("--version", action="version", version=f"huecheck {__version__}")
    a = ap.parse_args(argv)

    try:
        ref, cand = K.load(a.reference), K.load(a.candidate)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"huecheck: error: {e}\n")
        return 2
    items = []

    # ---- elements
    re_, rbg = K.detect_elements(ref, gap=a.gap)
    ce, cbg = K.detect_elements(cand, gap=a.gap)
    st, de = grade(rbg, cbg, a.tolerance)
    items.append({"check": "background", "status": st, "delta_e": round(de, 2), "reference": K.hexs(rbg), "candidate": K.hexs(cbg),
                  "where": "page background", "box": [0, 0, ref.width, ref.height],
                  "change": "" if st == K.GREEN else K.describe_colour_change(K.rgb_to_lab(rbg), K.rgb_to_lab(cbg))})
    pairs, miss_r, miss_c = K.match_elements(re_, ref, ce, cand)
    sx, sy = ref.width / cand.width, ref.height / cand.height
    for i, j, _ in pairs:
        r, c = re_[i], ce[j]
        rf, rink, _ = K.element_colours(ref, r["box"], r["fill"])
        cf, cink, _ = K.element_colours(cand, c["box"], c["fill"])
        checks = []
        if r["fill"] != r["bg"] or c["fill"] != c["bg"]:
            checks.append(("fill", rf, cf))
        if rink and cink and r["children"] == 0 and c["children"] == 0:
            checks.append(("ink", rink, cink))
        for kind, x, y in checks:
            st, de = grade(x, y, a.tolerance)
            items.append({"check": f"element {kind}", "status": st, "delta_e": round(de, 2), "reference": K.hexs(x),
                          "candidate": K.hexs(y), "where": where(r["box"]), "box": list(r["box"]),
                          "candidate_box": [round(v) for v in K.scale_box(c["box"], sx, sy)],
                          "change": "" if st == K.GREEN else K.describe_colour_change(K.rgb_to_lab(x), K.rgb_to_lab(y))})

    # ---- palette
    exact_r = exact_share(ref)
    pr = K.palette(ref, k=a.colors * 3, min_share=0.001)
    if exact_r is not None:  # flat colours only; gradients are covered by elements and regions
        pr = [(rgb, sh) for rgb, sh in pr if exact_r.get(rgb, 0) >= 0.5 * sh]
    pr = pr[: a.colors]
    pc = K.palette(cand, k=max(a.colors * 2, 24), min_share=0.001)
    exact_c = exact_share(cand)
    pc_lab = [(rgb, share, K.rgb_to_lab(rgb)) for rgb, share in pc]
    matched_c = set()
    for rgb, share in pr:
        lab = K.rgb_to_lab(rgb)
        near = min(((K.delta_e(lab, cl), crgb, cs) for crgb, cs, cl in pc_lab), default=(999, None, 0))
        own = exact_r.get(rgb, share) if exact_r is not None else share
        if exact_c is not None and exact_c.get(rgb, 0) >= own * 0.3:
            st, msg, cr = K.GREEN, f"present ({100 * exact_c[rgb]:.2f}% of candidate vs {100 * share:.2f}%)", rgb
        elif near[0] <= a.tolerance:
            st, msg, cr = K.YELLOW, f"closest candidate colour {K.hexs(near[1])} (Delta E {near[0]:.2f})", near[1]
        elif near[0] <= 15:
            st, cr = K.RED, near[1]
            msg = f"not found; closest is {K.hexs(near[1])} (Delta E {near[0]:.1f}: {K.describe_colour_change(lab, K.rgb_to_lab(near[1]))})"
        else:
            st, cr, msg = K.RED, None, "missing from the candidate"
        if cr is not None and near[1] is not None and near[0] <= 15:
            matched_c.add(near[1])
        if exact_c is not None and exact_c.get(rgb, 0) and st != K.GREEN:
            msg += f"; the exact colour covers only {100 * exact_c[rgb]:.2f}% (reference {100 * share:.2f}%)"
        items.append({"check": "palette", "status": st, "delta_e": round(near[0], 2) if st != K.GREEN else 0.0,
                      "reference": K.hexs(rgb), "candidate": K.hexs(cr) if cr else None,
                      "where": f"{100 * share:.2f}% of reference", "change": msg})
    pr_lab = [K.rgb_to_lab(rgb) for rgb, _ in pr]
    for crgb, cs, cl in pc_lab:
        if cs < 0.003 or crgb in matched_c or (exact_c is not None and exact_c.get(crgb, 0) < 0.5 * cs):
            continue
        near = min((K.delta_e(cl, l) for l in pr_lab), default=999)
        if near > max(a.tolerance, 6):
            items.append({"check": "palette", "status": K.RED, "delta_e": round(near, 2), "reference": None,
                          "candidate": K.hexs(crgb), "where": f"{100 * cs:.2f}% of candidate",
                          "change": "new colour not in the reference palette"})

    # ---- cast and region grid
    cols, rows = K.grid_shape(ref, max(1, a.grid))
    gr, gc = K.grid_means(ref, cols, rows), K.grid_means(cand, cols, rows)
    cell_de, cell_st = [], []
    for jj in range(rows):
        rowd, rows_ = [], []
        for ii in range(cols):
            x, y = gr.getpixel((ii, jj)), gc.getpixel((ii, jj))
            s, d = grade(x, y, a.tolerance)
            rowd.append(d)
            rows_.append(s)
        cell_de.append(rowd)
        cell_st.append(rows_)
    mean_r = gr.resize((1, 1), Image.BOX).getpixel((0, 0))
    mean_c = gc.resize((1, 1), Image.BOX).getpixel((0, 0))
    lr, lc = K.rgb_to_lab(mean_r), K.rgb_to_lab(mean_c)
    cast = {"reference_mean": K.hexs(mean_r), "candidate_mean": K.hexs(mean_c), "delta_e": round(K.delta_e(lr, lc), 2),
            "a_shift": round(lc[1] - lr[1], 2), "b_shift": round(lc[2] - lr[2], 2)}
    tone = []
    if cast["b_shift"] >= 1.5:
        tone.append("warmer/yellower")
    elif cast["b_shift"] <= -1.5:
        tone.append("cooler/bluer")
    if cast["a_shift"] >= 1.5:
        tone.append("more magenta")
    elif cast["a_shift"] <= -1.5:
        tone.append("greener")
    cast["description"] = ", ".join(tone + ([K.describe_colour_change(lr, lc)] if cast["delta_e"] >= 0.5 else [])) or "no overall cast"

    photo = (ref.getcolors(4096) is None)
    flat = [s for row in cell_st for s in row]
    if photo or a.regions:
        for jj in range(rows):
            for ii in range(cols):
                if cell_st[jj][ii] == K.RED:
                    box = K.cell_box(ii, jj, cols, rows, ref.width, ref.height)
                    x, y = gr.getpixel((ii, jj)), gc.getpixel((ii, jj))
                    items.append({"check": "region", "status": K.RED, "delta_e": round(cell_de[jj][ii], 2), "reference": K.hexs(x),
                                  "candidate": K.hexs(y), "where": where(box), "box": list(box),
                                  "change": K.describe_colour_change(K.rgb_to_lab(x), K.rgb_to_lab(y))})

    # merge identical element findings (e.g. every word of one paragraph)
    merged = {}
    for it in items:
        if not it["check"].startswith("element"):
            merged[id(it)] = it
            continue
        key = (it["check"], it["reference"], it["candidate"])
        if key in merged:
            m_ = merged[key]
            m_["boxes"].append(it["box"])
            b, nb = m_["box"], it["box"]
            m_["box"] = [min(b[0], nb[0]), min(b[1], nb[1]), max(b[2], nb[2]), max(b[3], nb[3])]
            m_["elements"] += 1
            m_["where"] = f"{m_['elements']} elements in " + where(m_["box"])
        else:
            it["elements"] = 1
            it["boxes"] = [it["box"]]
            merged[key] = it
    items = list(merged.values())
    counts = {s: sum(1 for it in items if it["status"] == s) for s in (K.GREEN, K.YELLOW, K.RED)}
    verdict = "DIFFERENT" if counts[K.RED] else ("NEAR_MATCH" if counts[K.YELLOW] else "IDENTICAL")
    passed = verdict == "IDENTICAL" or (verdict == "NEAR_MATCH" and a.allow_similar)
    items.sort(key=lambda it: (K.ORDER[it["status"]], -it["delta_e"]))

    # ---- map
    out = a.output or K.default_out(a.candidate, "hue")
    m = K.dim(ref).convert("RGBA")
    over = Image.new("RGBA", ref.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for jj in range(rows):
        for ii in range(cols):
            box = K.cell_box(ii, jj, cols, rows, ref.width, ref.height)
            d.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=K.PAINT[cell_st[jj][ii]] + (70,))
    m = Image.alpha_composite(m, over).convert("RGB")
    dm = ImageDraw.Draw(m)
    for it in items:
        if it["status"] != K.GREEN and it.get("box") and it["check"].startswith("element"):
            for b in it.get("boxes", [it["box"]]):
                dm.rectangle(b, outline=K.PAINT[it["status"]], width=3)
            b = it.get("boxes", [it["box"]])[0]
            K.label(dm, (b[0], max(0, b[1] - 20)), f"{it['check'].split()[1]} dE {it['delta_e']:.1f}", K.PAINT[it["status"]], 12)
    # swatch strip: reference palette vs closest candidate colour
    sw = 36
    strip = Image.new("RGB", (m.width, sw * 2 + 12), (24, 24, 28))
    ds = ImageDraw.Draw(strip)
    pal_items = [it for it in items if it["check"] == "palette" and it["reference"]]
    for k_, it in enumerate(sorted(pal_items, key=lambda it: it["where"])[: m.width // (sw + 6)]):
        x = 6 + k_ * (sw + 6)
        ds.rectangle((x, 4, x + sw, 4 + sw), fill=K.parse_hex(it["reference"]))
        if it["candidate"]:
            ds.rectangle((x, 8 + sw, x + sw, 8 + 2 * sw), fill=K.parse_hex(it["candidate"]))
        ds.rectangle((x - 2, 2, x + sw + 2, 10 + 2 * sw), outline=K.PAINT[it["status"]], width=2)
    full = Image.new("RGB", (m.width, m.height + strip.height))
    full.paste(m, (0, 0))
    full.paste(strip, (0, m.height))
    outputs = {"map": out}
    try:
        full.save(out)
        if a.sheet:
            sp = os.path.splitext(out)[0] + ".sheet.png"
            K.side_by_side([ref, cand, full], ["reference", "candidate", "colour map"]).save(sp)
            outputs["sheet"] = sp
    except OSError as e:
        sys.stderr.write(f"huecheck: error: could not write {out}: {e}\n")
        return 2

    shown = [it for it in items if a.show_green or it["status"] != K.GREEN]
    report = {"verdict": verdict, "pass": passed, "tolerance": a.tolerance,
              "counts": counts, "elements": {"reference": len(re_), "candidate": len(ce), "matched": len(pairs),
                                             "unmatched_reference": len(miss_r), "unmatched_candidate": len(miss_c)},
              "cast": cast, "grid": {"size": [cols, rows], "green": flat.count(K.GREEN), "yellow": flat.count(K.YELLOW),
                                     "red": flat.count(K.RED)},
              "items": shown[: max(a.top, 0)] if not a.json else shown, "outputs": outputs}
    if a.json:
        print(json.dumps(report, indent=2))
        return 0 if passed else 1
    print(f"huecheck {verdict}  ({'PASS' if passed else 'FAIL'})")
    print(f"  checked {len(items)} colours: elements, palette, background" + (", regions" if photo or a.regions else ""))
    print(f"  green  {counts[K.GREEN]:>4}  exactly the same colour")
    print(f"  yellow {counts[K.YELLOW]:>4}  close (Delta E <= {a.tolerance})")
    print(f"  red    {counts[K.RED]:>4}  different, missing or new")
    print(f"  overall cast: {cast['description']} (mean colour {cast['reference_mean']} -> {cast['candidate_mean']}, Delta E {cast['delta_e']})")
    print(f"  grid {cols}x{rows}: {flat.count(K.GREEN)} same, {flat.count(K.YELLOW)} close, {flat.count(K.RED)} different cells")
    if miss_r or miss_c:
        print(f"  note: {len(miss_r)} reference / {len(miss_c)} candidate elements had no counterpart (moved, missing or new; see layoutcheck)")
    for it in shown[: a.top]:
        pair = f"{it['reference'] or '-'} -> {it['candidate'] or '-'}"
        de = f"  dE {it['delta_e']:.2f}" if it["status"] != K.GREEN else ""
        print(f"    [{it['status']:<6}] {it['check']:<13} {it['where']}: {pair}{de}" + (f"  ({it['change']})" if it["change"] else ""))
    if len(shown) > a.top:
        print(f"    ... {len(shown) - a.top} more (use --top or --json)")
    print(f"  map: {out}" + (f"\n  sheet: {outputs['sheet']}" if "sheet" in outputs else ""))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
