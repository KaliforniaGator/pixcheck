#!/usr/bin/env python3
"""
vidcheck - compare a candidate video (or animated GIF/PNG/WebP) with a reference, frame by frame.

Frames are paired in time (after detecting whether one video starts late) and every pixel is compared:

    GREEN   frame identical to the reference frame
    YELLOW  similar: small differences only (compression noise, anti-aliasing), under --frame-red-pct red pixels
    RED     visibly different frame, or a frame that exists in only one video

It also compares the format (resolution, frame rate, duration, frame count, audio), reports a start offset,
groups frames into time ranges ("1.33 s - 1.47 s: different"), and writes a timeline image and the worst frames
side by side.

Usage:
    python vidcheck.py reference.mp4 candidate.mp4
    python vidcheck.py reference.gif candidate.gif --json

Needs ffmpeg/ffprobe for video files; animated GIF/PNG/WebP work with Pillow alone.
Exit codes: 0 = pass, 1 = differences found, 2 = error.   Requires: Pillow
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixkit as K  # noqa: E402
from PIL import Image, ImageChops, ImageDraw, ImageSequence  # noqa: E402

__version__ = "1.0.0"
ANIM_EXT = {".gif", ".png", ".apng", ".webp"}


# ---------------------------------------------------------------- reading

class Source:
    def __init__(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"file not found: {path}")
        self.path = path
        self.frames_pil = None
        ext = os.path.splitext(path)[1].lower()
        if ext in ANIM_EXT:
            im = Image.open(path)
            frames, durs = [], []
            for f in ImageSequence.Iterator(im):
                durs.append(f.info.get("duration", 100) or 100)
                frames.append(f.convert("RGB"))
            self.frames_pil = frames
            self.starts = [sum(durs[:i]) / 1000.0 for i in range(len(durs))]
            self.width, self.height = frames[0].size
            self.nb_frames = len(frames)
            self.duration = sum(durs) / 1000.0
            common = max(set(durs), key=durs.count) if durs else 100
            self.fps = round(1000.0 / common, 3)
            self.audio = False
            self.codec = ext.lstrip(".")
            return
        if not shutil.which("ffprobe") or not shutil.which("ffmpeg"):
            raise RuntimeError("ffmpeg/ffprobe are needed for video files (https://ffmpeg.org/download.html); "
                               "animated GIF/PNG/WebP work without them")
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "stream=codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,duration:format=duration",
                            "-of", "json", path], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"ffprobe could not read {path}: {r.stderr.strip()[:200]}")
        info = json.loads(r.stdout)
        vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
        if not vs:
            raise RuntimeError(f"no video stream in {path}")
        v = vs[0]
        self.width, self.height = int(v["width"]), int(v["height"])
        rate = v.get("avg_frame_rate") if v.get("avg_frame_rate") not in (None, "0/0") else v.get("r_frame_rate", "0/1")
        self.fps = float(Fraction(rate)) if rate and rate != "0/0" else 0.0
        self.duration = float(v.get("duration") or info.get("format", {}).get("duration") or 0)
        self.nb_frames = int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else round(self.duration * self.fps)
        self.audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
        self.codec = v.get("codec_name", "?")

    def frames(self, w, h, fps):
        """Yield RGB frames of size w x h, resampled to `fps`."""
        if self.frames_pil is not None:
            import bisect
            n = max(1, round(self.duration * fps))
            for k in range(n):
                f = self.frames_pil[max(0, bisect.bisect_right(self.starts, (k + 0.5) / fps) - 1)]
                yield f if f.size == (w, h) else f.resize((w, h), Image.BOX)
            return
        cmd = ["ffmpeg", "-v", "error", "-i", self.path, "-an", "-vf", f"fps={fps},scale={w}:{h}:flags=area",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        size = w * h * 3
        try:
            while True:
                buf = p.stdout.read(size)
                if len(buf) < size:
                    break
                yield Image.frombytes("RGB", (w, h), buf)
        finally:
            p.stdout.close()
            p.wait()


def classify(a, b, tol):
    d = ImageChops.difference(a, b)
    r, g, bl = d.split()
    m = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = m.histogram()
    n = a.width * a.height
    exact = hist[0]
    similar = sum(hist[1: tol + 1])
    return exact, similar, n - exact - similar, m


def diff_map(m, tol):
    lut = [0] + [1] * tol + [2] * (255 - tol)
    cls = m.point(lut)
    pal = Image.new("P", m.size)
    pal.putpalette([0, 200, 70, 255, 205, 0, 235, 30, 30] + [0] * 759)
    pal.paste(cls)
    return pal.convert("RGB")


def best_offset(ta, tb, max_shift):
    """Frame offset of b relative to a (positive: b starts late) that makes the tiny thumbnails agree best."""
    def cost(o):
        pairs = [(ta[i], tb[i + o]) for i in range(len(ta)) if 0 <= i + o < len(tb)][:300]
        if len(pairs) < max(5, min(len(ta), len(tb)) // 3):
            return None
        tot = 0
        for x, y in pairs:
            h = ImageChops.difference(x, y).histogram()
            tot += sum(i * c for i, c in enumerate(h))
        return tot / len(pairs)
    base = cost(0)
    best = (base, 0)
    for o in range(-max_shift, max_shift + 1):
        c = cost(o)
        if c is not None and (best[0] is None or c < best[0]):
            best = (c, o)
    if best[1] != 0 and base is not None and best[0] > 0.8 * base:
        return 0, base
    return best[1], best[0]


def fmt_t(sec):
    return f"{sec:.2f} s" if sec < 60 else f"{int(sec // 60)}:{sec % 60:05.2f}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="vidcheck", description="Compare two videos frame by frame.")
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("-o", "--output", help="timeline image path (default <candidate>.timeline.png)")
    ap.add_argument("-t", "--tolerance", type=int, default=32, help="max channel difference still counted as similar (default 32)")
    ap.add_argument("--frame-red-pct", type=float, default=0.5, help="a frame with more red pixels than this %% is red (default 0.5)")
    ap.add_argument("--fps", type=float, help="compare at this frame rate (default: the reference's, reduced to stay under --max-frames)")
    ap.add_argument("--max-frames", type=int, default=1800, help="cap on compared frames (default 1800)")
    ap.add_argument("--max-width", type=int, default=640, help="compare at most this wide (default 640; 0 = full size)")
    ap.add_argument("--max-shift", type=float, default=2.0, help="search a start offset of up to this many seconds (default 2; 0 = off)")
    ap.add_argument("--worst", type=int, default=3, help="write this many worst frames side by side (default 3)")
    ap.add_argument("--top", type=int, default=12, help="how many time ranges to list (default 12)")
    ap.add_argument("--allow-similar", action="store_true", help="pass (exit 0) when nothing is red")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    ap.add_argument("--version", action="version", version=f"vidcheck {__version__}")
    a = ap.parse_args(argv)

    try:
        R, C = Source(a.reference), Source(a.candidate)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"vidcheck: error: {e}\n")
        return 2

    items = []

    def meta(name, rv, cv, red_if, why=""):
        st = K.GREEN if rv == cv else (K.RED if red_if else K.YELLOW)
        items.append({"status": st, "check": name, "reference": rv, "candidate": cv, "change": why if st != K.GREEN else ""})
    meta("resolution", f"{R.width}x{R.height}", f"{C.width}x{C.height}", True, "different size; frames are scaled to compare")
    meta("frame rate", round(R.fps, 3), round(C.fps, 3), abs(R.fps - C.fps) > 0.01)
    meta("duration", round(R.duration, 3), round(C.duration, 3), abs(R.duration - C.duration) > max(0.05, 1.5 / max(R.fps, 1)))
    meta("frame count", R.nb_frames, C.nb_frames, R.nb_frames != C.nb_frames and abs(R.duration - C.duration) > 0.05,
         "same duration, different frame count (frames merged, dropped or duplicated)")
    meta("audio", R.audio, C.audio, True, "audio present in only one (audio content is not compared)")

    fps = a.fps or R.fps or 10
    if max(R.duration, C.duration) * fps > a.max_frames:
        fps = a.max_frames / max(R.duration, C.duration)
    w = R.width if not a.max_width or R.width <= a.max_width else a.max_width
    h = max(2, round(R.height * w / R.width))

    # pass 1: tiny thumbnails for offset detection
    offset, cost = 0, None
    if a.max_shift > 0:
        tw, th = 32, max(2, round(32 * R.height / R.width))
        ta = [f.convert("L") for f in R.frames(tw, th, fps)]
        tb = [f.convert("L") for f in C.frames(tw, th, fps)]
        offset, cost = best_offset(ta, tb, int(a.max_shift * fps))
    if offset:
        items.append({"status": K.RED, "check": "start offset", "reference": 0, "candidate": round(offset / fps, 3),
                      "change": f"the candidate starts {abs(offset)} frame(s) ({abs(offset) / fps:.3f} s) "
                                f"{'late' if offset > 0 else 'early'}; frames are compared with this offset"})

    # pass 2: full comparison
    rows = []  # (t, status, red_pct, yellow_pct)
    worst = []
    gr, gc = R.frames(w, h, fps), C.frames(w, h, fps)
    skip_r, skip_c = max(0, -offset), max(0, offset)
    for _ in range(skip_c):
        next(gc, None)
    for _ in range(skip_r):
        next(gr, None)
    k = 0
    while True:
        fr, fc = next(gr, None), next(gc, None)
        if fr is None and fc is None:
            break
        t = (k + skip_r) / fps
        if fr is None or fc is None:
            rows.append((t, K.RED, 100.0, 0.0, "only in " + ("candidate" if fr is None else "reference")))
        else:
            ex, si, di, m = classify(fr, fc, a.tolerance)
            n = w * h
            rp, yp = 100.0 * di / n, 100.0 * si / n
            st = K.GREEN if ex == n else (K.RED if rp > a.frame_red_pct else K.YELLOW)
            rows.append((t, st, rp, yp, ""))
            if st != K.GREEN and a.worst > 0:
                worst.append((rp + yp / 100, k, t, fr, fc, m))
                worst.sort(key=lambda x: -x[0])
                del worst[a.worst:]
        k += 1
    if not rows:
        sys.stderr.write("vidcheck: error: no frames could be decoded\n")
        return 2

    # segments
    segs = []
    for t, st, rp, yp, why in rows:
        if segs and segs[-1]["status"] == st and segs[-1]["why"] == why:
            s = segs[-1]
            s["end"], s["frames"] = t, s["frames"] + 1
            s["max_red_pct"] = max(s["max_red_pct"], rp)
        else:
            segs.append({"status": st, "start": t, "end": t, "frames": 1, "max_red_pct": rp, "why": why})
    for s in segs:
        if s["status"] == K.GREEN:
            continue
        span = f"{fmt_t(s['start'])} - {fmt_t(s['end'] + 1 / fps)}" if s["frames"] > 1 else f"at {fmt_t(s['start'])}"
        what = s["why"] or ("visibly different" if s["status"] == K.RED else "small differences only")
        items.append({"status": s["status"], "check": "frames", "reference": None, "candidate": None,
                      "start_s": round(s["start"], 3), "end_s": round(s["end"] + 1 / fps, 3), "frames": s["frames"],
                      "max_red_pct": round(s["max_red_pct"], 3),
                      "change": f"{span} ({s['frames']} frame{'s' if s['frames'] > 1 else ''}): {what}, up to {s['max_red_pct']:.2f}% red pixels"})

    fc_ = {st: sum(1 for r in rows if r[1] == st) for st in (K.GREEN, K.YELLOW, K.RED)}
    first_div = next((r[0] for r in rows if r[1] != K.GREEN), None)
    has_red = any(it["status"] == K.RED for it in items)
    has_yel = any(it["status"] == K.YELLOW for it in items)
    verdict = "DIFFERENT" if has_red else ("NEAR_MATCH" if has_yel else "IDENTICAL")
    passed = verdict == "IDENTICAL" or (verdict == "NEAR_MATCH" and a.allow_similar)

    # timeline image
    out = a.output or K.default_out(a.candidate, "timeline")
    TW, TH = 1200, 150
    tl = Image.new("RGB", (TW, TH), (24, 24, 28))
    d = ImageDraw.Draw(tl)
    n = len(rows)
    for idx, (t, st, rp, yp, _) in enumerate(rows):
        x0, x1 = int(idx * TW / n), max(int(idx * TW / n) + 1, int((idx + 1) * TW / n))
        d.rectangle((x0, 0, x1 - 1, 40), fill=K.PAINT[st])
        bar = int(min(100.0, rp * 10) / 100 * 80)
        d.rectangle((x0, 140 - bar, x1 - 1, 140), fill=(235, 30, 30))
    f = K.font(12)
    total = rows[-1][0] + 1 / fps
    for sec in range(0, int(total) + 1):
        x = int(sec / total * TW)
        d.line((x, 40, x, 48), fill=(200, 200, 200))
        d.text((x + 2, 44), f"{sec}s", font=f, fill=(200, 200, 200))
    d.text((6, 60), "red pixels per frame (x10, capped at 10%)", font=f, fill=(160, 160, 160))
    outputs = {"timeline": out}
    try:
        tl.save(out)
        for rank, (_, kk, t, fr, fcand, m) in enumerate(sorted(worst, key=lambda x: x[2]), 1):
            p = os.path.splitext(out)[0].replace(".timeline", "") + f".frame{rank}.png"
            K.side_by_side([fr, fcand, diff_map(m, a.tolerance)], [f"reference @ {fmt_t(t)}", "candidate", "diff"], max_panel=640).save(p)
            outputs[f"frame{rank}"] = p
    except OSError as e:
        sys.stderr.write(f"vidcheck: error: could not write {out}: {e}\n")
        return 2

    report = {"verdict": verdict, "pass": passed, "compared": {"fps": round(fps, 3), "size": f"{w}x{h}", "frames": n,
                                                               "offset_frames": offset},
              "frames": {"green": fc_[K.GREEN], "yellow": fc_[K.YELLOW], "red": fc_[K.RED]},
              "first_difference_s": round(first_div, 3) if first_div is not None else None,
              "items": [it for it in items if it["status"] != K.GREEN] + [it for it in items if it["status"] == K.GREEN and it["check"] != "frames"],
              "outputs": outputs}
    if a.json:
        print(json.dumps(report, indent=2))
        return 0 if passed else 1
    print(f"vidcheck {verdict}  ({'PASS' if passed else 'FAIL'})")
    print(f"  reference  {R.width}x{R.height} {R.fps:.3f} fps {R.duration:.2f} s {R.nb_frames} frames ({R.codec}{', audio' if R.audio else ''})")
    print(f"  candidate  {C.width}x{C.height} {C.fps:.3f} fps {C.duration:.2f} s {C.nb_frames} frames ({C.codec}{', audio' if C.audio else ''})")
    print(f"  compared {n} frames at {fps:.3f} fps, {w}x{h}" + (f", candidate offset {offset:+d} frame(s)" if offset else ""))
    print(f"  green  {fc_[K.GREEN]:>5}  identical frames")
    print(f"  yellow {fc_[K.YELLOW]:>5}  small differences only")
    print(f"  red    {fc_[K.RED]:>5}  visibly different (or missing) frames")
    if first_div is not None:
        print(f"  first difference at {fmt_t(first_div)}")
    shown = [it for it in items if it["status"] != K.GREEN]
    for it in shown[: a.top + 6]:
        if it["check"] == "frames":
            print(f"    [{it['status']:<6}] {it['change']}")
        else:
            print(f"    [{it['status']:<6}] {it['check']}: {it['reference']} -> {it['candidate']}" + (f"  ({it['change']})" if it["change"] else ""))
    if len(shown) > a.top + 6:
        print(f"    ... {len(shown) - a.top - 6} more (use --json)")
    for k_, v in outputs.items():
        print(f"  {k_}: {v}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
