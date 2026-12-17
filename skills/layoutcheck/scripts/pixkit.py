"""
pixkit - shared helpers for the pixcheck family of visual-parity skills.

The canonical copy lives in skills/_shared/pixkit.py; each skill's scripts/ folder carries an identical copy so
every skill folder works on its own. tests/run_tests.py checks that the copies match.
"""

from __future__ import annotations

import math
import os
import sys
from collections import Counter

FAMILY = ("pixcheck", "brightnesscheck", "huecheck", "layoutcheck", "contrastcheck", "vidcheck")


def require_pillow(tool):
    """Import Pillow, or re-run the calling script with a skill .venv that has it (created by the installer)."""
    try:
        import PIL  # noqa: F401
        return
    except ImportError:
        pass
    import subprocess
    here = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))
    roots = [here] + [os.path.join(os.path.dirname(here), n) for n in FAMILY]
    if not os.environ.get("PIXKIT_REEXEC"):
        for root in roots:
            for py in (os.path.join(root, ".venv", "bin", "python"), os.path.join(root, ".venv", "Scripts", "python.exe")):
                if os.path.isfile(py):
                    os.environ["PIXKIT_REEXEC"] = "1"
                    sys.exit(subprocess.call([py, os.path.abspath(sys.argv[0])] + sys.argv[1:]))
    sys.stderr.write(f"{tool} needs Pillow. Run the installer (install.sh / install.ps1) or:  pip install pillow\n")
    sys.exit(2)


require_pillow(os.path.basename(sys.argv[0]).replace(".py", "") or "pixkit")

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont  # noqa: E402

GREEN, YELLOW, RED = "green", "yellow", "red"
PAINT = {GREEN: (0, 200, 70), YELLOW: (255, 205, 0), RED: (235, 30, 30)}
ORDER = {RED: 0, YELLOW: 1, GREEN: 2}


# ---------------------------------------------------------------- loading

def load(path, matte=(255, 255, 255)):
    """Open an image as RGB. Transparent areas are flattened onto `matte`."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"file not found: {path}")
    img = Image.open(path)
    img.load()
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, matte + (255,))
        return Image.alpha_composite(bg, img).convert("RGB")
    return img.convert("RGB")


def parse_hex(s):
    s = s.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f"not a hex colour: {s!r}")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def hexs(rgb):
    return "#{:02X}{:02X}{:02X}".format(*[int(round(v)) for v in rgb[:3]])


# ---------------------------------------------------------------- colour science

def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rel_luminance(rgb):
    """WCAG relative luminance of an sRGB colour (0..1)."""
    r, g, b = (_lin(v) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a, b):
    la, lb = rel_luminance(a), rel_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def rgb_to_lab(rgb):
    """sRGB (0..255) to CIE L*a*b* (D65)."""
    r, g, b = (_lin(v) for v in rgb[:3])
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = (0.2126729 * r + 0.7151522 * g + 0.0721750 * b)
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = f(x), f(y), f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def lab_to_lch(lab):
    L, a, b = lab
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def delta_e(lab1, lab2):
    """CIEDE2000 colour difference. Under 1: not perceptible; 1-2: perceptible on close look; over 5: clearly different."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cb = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cb ** 7 / (Cb ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if C1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if C2p else 0.0
    dLp, dCp = L2 - L1, C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    else:
        dhp = h2p - h1p
        if dhp > 180:
            dhp -= 360
        elif dhp < -180:
            dhp += 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))
    Lbp, Cbp = (L1 + L2) / 2, (C1p + C2p) / 2
    if C1p * C2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2
    else:
        hbp = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    T = (1 - 0.17 * math.cos(math.radians(hbp - 30)) + 0.24 * math.cos(math.radians(2 * hbp))
         + 0.32 * math.cos(math.radians(3 * hbp + 6)) - 0.20 * math.cos(math.radians(4 * hbp - 63)))
    dtheta = 30 * math.exp(-(((hbp - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lbp - 50) ** 2 / math.sqrt(20 + (Lbp - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cbp, 1 + 0.015 * Cbp * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh))


def hue_shift(h1, h2):
    """Signed smallest angle from hue h1 to h2, in degrees."""
    return (h2 - h1 + 180) % 360 - 180


def describe_colour_change(lab1, lab2):
    """A short plain-words description: 'lighter by 4 L*, less saturated, hue +12 deg'."""
    L1, C1, h1 = lab_to_lch(lab1)
    L2, C2, h2 = lab_to_lch(lab2)
    parts = []
    if abs(L2 - L1) >= 1:
        parts.append(f"{'lighter' if L2 > L1 else 'darker'} by {abs(L2 - L1):.1f} L*")
    if abs(C2 - C1) >= 2:
        parts.append(f"{'more' if C2 > C1 else 'less'} saturated (chroma {C1:.0f} -> {C2:.0f})")
    if min(C1, C2) >= 8 and abs(hue_shift(h1, h2)) >= 3:
        parts.append(f"hue {hue_shift(h1, h2):+.0f} deg")
    return ", ".join(parts) or "slightly different"


# ---------------------------------------------------------------- grids

def grid_means(img, cols, rows):
    """Mean colour of each cell of a cols x rows grid (box filter), as a cols x rows RGB image."""
    return img.resize((cols, rows), Image.BOX)


def grid_shape(img, cols):
    rows = max(1, round(cols * img.height / img.width))
    return cols, rows


def cell_box(i, j, cols, rows, w, h):
    return (round(i * w / cols), round(j * h / rows), round((i + 1) * w / cols), round((j + 1) * h / rows))


# ---------------------------------------------------------------- palettes

def palette(img, k=12, min_share=0.002, merge_de=3.0, max_side=400):
    """Dominant colours as [(rgb, share)], largest first. Exact colours are counted first, then near-identical ones merged."""
    small = img if max(img.size) <= max_side else img.resize(
        (max(1, img.width * max_side // max(img.size)), max(1, img.height * max_side // max(img.size))), Image.NEAREST)
    counts = Counter(small.getdata())
    total = small.width * small.height
    if len(counts) > 4096:  # photo-like: quantize
        q = small.quantize(colors=64, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette()
        counts = Counter()
        for n, idx in q.getcolors(256) or []:
            counts[tuple(pal[idx * 3: idx * 3 + 3])] += n
    groups = []  # [rgb, lab, n]
    for rgb, n in counts.most_common(600):
        lab = rgb_to_lab(rgb)
        for g in groups:
            if delta_e(g[1], lab) <= merge_de:
                g[2] += n
                break
        else:
            groups.append([rgb, lab, n])
    groups.sort(key=lambda g: -g[2])
    return [(g[0], g[2] / total) for g in groups if g[2] / total >= min_share][:k]


def most_common_colour(img):
    c = img.getcolors(img.width * img.height)
    return max(c)[1] if c else (255, 255, 255)


def border_colour(img):
    w, h = img.size
    strips = [img.crop((0, 0, w, 1)), img.crop((0, h - 1, w, h)), img.crop((0, 0, 1, h)), img.crop((w - 1, 0, w, h))]
    cnt = Counter()
    for s in strips:
        for n, c in s.getcolors(s.width * s.height) or []:
            cnt[c] += n
    return cnt.most_common(1)[0][0]


# ---------------------------------------------------------------- element detection

def _diff_mask(img, bgs, threshold):
    """255 where a pixel differs from every colour in `bgs` by more than `threshold` (largest channel difference)."""
    out = None
    for bg in bgs:
        d = ImageChops.difference(img, Image.new("RGB", img.size, bg))
        r, g, b = d.split()
        m = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > threshold else 0)
        out = m if out is None else ImageChops.darker(out, m)
    return out


def _components(mask):
    """Connected components (8-connected) of a 0/255 'L' mask, as bounding boxes. Run-length + union-find."""
    w, h = mask.size
    data = mask.tobytes()
    parent = []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    runs_prev, boxes = [], []
    for y in range(h):
        row = data[y * w:(y + 1) * w]
        runs = []
        x = row.find(b"\xff")
        while x != -1:
            e = row.find(b"\x00", x)
            e = w if e == -1 else e
            rid = len(parent)
            parent.append(rid)
            boxes.append([x, y, e, y + 1])
            runs.append((x, e, rid))
            x = row.find(b"\xff", e)
        i = j = 0
        while i < len(runs) and j < len(runs_prev):
            a0, a1, ra = runs[i]
            b0, b1, rb = runs_prev[j]
            if a0 <= b1 and b0 <= a1:  # touching incl. diagonal
                pa, pb = find(ra), find(rb)
                if pa != pb:
                    parent[pa] = pb
            if a1 < b1:
                i += 1
            else:
                j += 1
        runs_prev = runs
    out = {}
    for rid, bx in enumerate(boxes):
        r = find(rid)
        if r in out:
            o = out[r]
            o[0], o[1], o[2], o[3] = min(o[0], bx[0]), min(o[1], bx[1]), max(o[2], bx[2]), max(o[3], bx[3])
        else:
            out[r] = list(bx)
    return [tuple(b) for b in out.values()]


def detect_elements(img, bg=None, gap=8, threshold=8, min_size=3, max_depth=3):
    """Find visual elements: groups of pixels that stand out from the background, merged across gaps <= `gap` px.
    Filled containers (cards, buttons) are searched again for the elements inside them.
    Returns dicts: box (x0,y0,x1,y1), depth, parent (index or None), bg (colour it sits on), fill (its own main colour)."""
    bg = tuple(bg) if bg else border_colour(img)
    elems = []

    def walk(region, origin, region_bg, depth, parent, outer=()):
        mask = _diff_mask(region, (region_bg,) + tuple(outer), threshold)
        size = gap + 1 if gap % 2 == 0 else gap + 2
        grouped = mask.filter(ImageFilter.MaxFilter(size)) if gap > 0 else mask
        for b in sorted(_components(grouped), key=lambda b: (b[1], b[0])):
            tight = mask.crop(b).getbbox()
            if not tight:
                continue
            box = (b[0] + tight[0], b[1] + tight[1], b[0] + tight[2], b[1] + tight[3])
            if box[2] - box[0] < min_size and box[3] - box[1] < min_size:
                continue
            if box[2] - box[0] >= region.width - 1 and box[3] - box[1] >= region.height - 1 and depth > 0:
                continue  # the container itself
            crop = region.crop(box)
            fill = most_common_colour(crop)
            gbox = (box[0] + origin[0], box[1] + origin[1], box[2] + origin[0], box[3] + origin[1])
            idx = len(elems)
            elems.append({"box": gbox, "depth": depth, "parent": parent, "bg": region_bg, "fill": fill, "children": 0})
            if parent is not None:
                elems[parent]["children"] += 1
            share = crop.getcolors(crop.width * crop.height)
            share = max(share)[0] / (crop.width * crop.height) if share else 0
            if depth + 1 < max_depth and fill != region_bg and share >= 0.35 and crop.width > 8 and crop.height > 8:
                walk(crop, gbox[:2], fill, depth + 1, idx, (region_bg,))

    walk(img, (0, 0), bg, 0, None)
    return elems, bg


def _thumb(img, box, n=12):
    return img.crop(box).convert("L").resize((n, n), Image.BILINEAR)


def thumb_distance(img_a, box_a, img_b, box_b):
    """0 (same look) .. 1 (unrelated)."""
    if box_a[2] <= box_a[0] or box_b[2] <= box_b[0]:
        return 1.0
    a, b = _thumb(img_a, box_a), _thumb(img_b, box_b)
    hist = ImageChops.difference(a, b).histogram()
    n = a.width * a.height
    return sum(i * c for i, c in enumerate(hist)) / (255.0 * n)


def scale_box(box, sx, sy):
    return (box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy)


def match_elements(ref_elems, ref_img, cand_elems, cand_img, max_cost=0.6):
    """Pair reference elements with candidate elements (greedy, lowest cost first).
    Cost mixes position, size and appearance. Candidate boxes are scaled to reference coordinates first.
    Returns (pairs [(ri, ci, cost)], unmatched_ref, unmatched_cand)."""
    sx, sy = ref_img.width / cand_img.width, ref_img.height / cand_img.height
    diag = math.hypot(ref_img.width, ref_img.height)
    cands = [scale_box(e["box"], sx, sy) for e in cand_elems]
    costs = []
    for i, r in enumerate(ref_elems):
        rb = r["box"]
        rw, rh = rb[2] - rb[0], rb[3] - rb[1]
        rcx, rcy = (rb[0] + rb[2]) / 2, (rb[1] + rb[3]) / 2
        for j, cb in enumerate(cands):
            cw, ch = cb[2] - cb[0], cb[3] - cb[1]
            dpos = math.hypot((cb[0] + cb[2]) / 2 - rcx, (cb[1] + cb[3]) / 2 - rcy) / diag
            if dpos > 0.35:
                continue
            dsize = abs(math.log((cw + 1) / (rw + 1))) + abs(math.log((ch + 1) / (rh + 1)))
            if dsize > 1.6:
                continue
            look = thumb_distance(ref_img, rb, cand_img, cand_elems[j]["box"])
            cost = 2.0 * dpos + 0.35 * dsize + 0.6 * look + (0.15 if r["depth"] != cand_elems[j]["depth"] else 0)
            if cost <= max_cost:
                costs.append((cost, i, j))
    costs.sort()
    used_r, used_c, pairs = set(), set(), []
    for cost, i, j in costs:
        if i in used_r or j in used_c:
            continue
        used_r.add(i)
        used_c.add(j)
        pairs.append((i, j, cost))
    return (sorted(pairs), [i for i in range(len(ref_elems)) if i not in used_r],
            [j for j in range(len(cand_elems)) if j not in used_c])


# ---------------------------------------------------------------- drawing

def font(size=14):
    for name in ("DejaVuSans.ttf", "Arial.ttf", "Helvetica.ttc", "/System/Library/Fonts/Helvetica.ttc",
                 "/System/Library/Fonts/Supplemental/Arial.ttf", "C:\\Windows\\Fonts\\arial.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def dim(img, strength=0.6):
    g = img.convert("L").convert("RGB")
    return Image.blend(g, Image.new("RGB", img.size, (255, 255, 255)), strength * 0.6)


def label(draw, xy, text, fill, size=13):
    f = font(size)
    x, y = xy
    tb = draw.textbbox((x, y), text, font=f)
    draw.rectangle((tb[0] - 3, tb[1] - 2, tb[2] + 3, tb[3] + 2), fill=fill)
    draw.text((x, y), text, font=f, fill=(0, 0, 0) if fill == PAINT[YELLOW] else (255, 255, 255))


def side_by_side(panels, titles, max_panel=900, pad=16, title_h=30, bg=(24, 24, 28)):
    scaled = []
    for p in panels:
        s = min(1.0, max_panel / max(p.size))
        scaled.append(p.resize((max(1, int(p.width * s)), max(1, int(p.height * s))), Image.LANCZOS) if s < 1 else p)
    W = sum(p.width for p in scaled) + pad * (len(scaled) + 1)
    H = max(p.height for p in scaled) + title_h + pad * 2
    sheet = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(sheet)
    f = font(16)
    x = pad
    for p, t in zip(scaled, titles):
        d.text((x, pad // 2 + 4), t, font=f, fill=(235, 235, 235))
        sheet.paste(p, (x, title_h + pad))
        x += p.width + pad
    return sheet


def default_out(cand_path, suffix):
    base, _ = os.path.splitext(cand_path)
    return f"{base}.{suffix}.png"


def pct(n, total):
    return round(100.0 * n / total, 4) if total else 0.0


def element_colours(img, box, fill=None, threshold=40):
    """(fill, ink, ink_share): the element's main colour, the main colour of what is drawn on it (text, icon), and how
    much of the box that ink covers. ink is None when nothing stands out from the fill. Anti-aliased edge pixels are
    ignored by taking the most common colour among the pixels that differ most from the fill."""
    crop = img.crop(box)
    fill = tuple(fill) if fill else most_common_colour(crop)
    n = crop.width * crop.height
    cols = crop.getcolors(n) or []
    far = [(c, rgb) for c, rgb in cols if max(abs(a - b) for a, b in zip(rgb, fill)) > threshold]
    if not far:
        return fill, None, 0.0
    peak = max(max(abs(a - b) for a, b in zip(rgb, fill)) for _, rgb in far)
    strong = [(c, rgb) for c, rgb in far if max(abs(a - b) for a, b in zip(rgb, fill)) >= 0.75 * peak]
    ink = max(strong)[1]
    return fill, ink, sum(c for c, _ in far) / n
