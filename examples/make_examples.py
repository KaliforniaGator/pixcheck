#!/usr/bin/env python3
"""Build the example inputs: a reference UI and a candidate with planted differences, plus two short videos.

    python examples/make_examples.py            # writes into examples/
Needs Pillow; the .mp4 files also need ffmpeg (skipped without it, the .gif versions are always made).

Planted differences in candidate.png:
  - "Sign up" button colour #4F46E5 -> #5B4FE0                  (huecheck)
  - hero banner about 12% darker                                (brightnesscheck)
  - second card moved down 12 px; third card title 2 px right   (layoutcheck)
  - "New" badge missing from the first card                     (layoutcheck, huecheck)
  - third card body text #374151 -> #A3A9B4 (low contrast)      (contrastcheck)
Planted differences in candidate video: starts 3 frames late, frames 40-44 lose the ball, the ball turns orange after 2 s.
"""
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))


def font(size, bold=False):
    names = (["Helvetica.ttc", "/System/Library/Fonts/Helvetica.ttc"] if not bold else []) + [
        "Arial Bold.ttf" if bold else "Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else
        "/System/Library/Fonts/Supplemental/Arial.ttf", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf"]
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            pass
    return ImageFont.load_default()


def ui(candidate=False):
    W, H = 1200, 760
    im = Image.new("RGB", (W, H), "#FFFFFF")
    d = ImageDraw.Draw(im)
    # nav
    d.text((48, 30), "Lumen", font=font(28, True), fill="#111827")
    for x, t in ((560, "Product"), (680, "Pricing"), (800, "Docs")):
        d.text((x, 38), t, font=font(18), fill="#4B5563")
    d.rounded_rectangle((1000, 26, 1150, 72), 10, fill="#5B4FE0" if candidate else "#4F46E5")
    d.text((1075, 49), "Sign up", font=font(18, True), fill="#FFFFFF", anchor="mm")
    # hero: vertical gradient
    top, bot = (30, 58, 138), (124, 58, 237)
    k = 0.88 if candidate else 1.0
    hero = Image.new("RGB", (1104, 270))
    hd = ImageDraw.Draw(hero)
    for y in range(270):
        t = y / 269
        hd.line((0, y, 1104, y), fill=tuple(int((a + (b - a) * t) * k) for a, b in zip(top, bot)))
    hm = Image.new("L", hero.size, 0)
    ImageDraw.Draw(hm).rounded_rectangle((0, 0, 1103, 269), 18, fill=255)
    im.paste(hero, (48, 100), hm)
    d.text((96, 160), "Ship visual parity", font=font(52, True), fill="#FFFFFF")
    d.text((98, 236), "Compare every pixel, colour and box against the reference.", font=font(22), fill="#E0E7FF")
    # cards
    cards = [("Pixels", "Exact matches in green,", "near misses in yellow."),
             ("Colour", "Palette and hue shifts,", "measured in Delta E."),
             ("Layout", "Every box, its position", "and its size.")]
    for i, (title, l1, l2) in enumerate(cards):
        x0 = 48 + i * 376
        y0 = 420 + (12 if candidate and i == 1 else 0)
        d.rounded_rectangle((x0, y0, x0 + 352, y0 + 280), 16, fill="#F3F4F6")
        tx = x0 + 28 + (2 if candidate and i == 2 else 0)
        d.text((tx, y0 + 30), title, font=font(28, True), fill="#111827")
        body = "#A3A9B4" if candidate and i == 2 else "#374151"
        d.text((x0 + 28, y0 + 86), l1, font=font(19), fill=body)
        d.text((x0 + 28, y0 + 116), l2, font=font(19), fill=body)
        if i == 0 and not candidate:
            d.rounded_rectangle((x0 + 260, y0 + 32, x0 + 324, y0 + 62), 15, fill="#10B981")
            d.text((x0 + 292, y0 + 47), "New", font=font(16, True), fill="#FFFFFF", anchor="mm")
        d.rounded_rectangle((x0 + 28, y0 + 200, x0 + 168, y0 + 248), 10, outline="#4F46E5", width=2)
        d.text((x0 + 98, y0 + 224), "Learn more", font=font(17, True), fill="#4F46E5", anchor="mm")
    return im


def frames(candidate=False, n=90, size=(320, 180)):
    out = []
    lead = 3 if candidate else 0
    for _ in range(lead):
        out.append(Image.new("RGB", size, "#0B1020"))
    for f in range(n - lead):
        im = Image.new("RGB", size, "#0B1020")
        d = ImageDraw.Draw(im)
        d.rectangle((0, 150, size[0], size[1]), fill="#1F2937")
        x = 20 + f * (size[0] - 60) / (n - 1)
        colour = "#F97316" if candidate and f >= 60 else "#38BDF8"
        if not (candidate and 40 <= f + lead <= 44):
            d.ellipse((x, 110, x + 36, 146), fill=colour)
        d.text((10, 8), f"frame {f:02d}", font=font(16), fill="#E5E7EB")
        out.append(im)
    return out


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else HERE
    os.makedirs(out, exist_ok=True)
    ui().save(os.path.join(out, "reference.png"))
    ui(True).save(os.path.join(out, "candidate.png"))
    for name, cand in (("reference-video", False), ("candidate-video", True)):
        fr = frames(cand)
        fr[0].save(os.path.join(out, name + ".gif"), save_all=True, append_images=fr[1:], duration=33, loop=0)
        if shutil.which("ffmpeg"):
            tmp = os.path.join(out, f".{name}-frames")
            os.makedirs(tmp, exist_ok=True)
            for i, f in enumerate(fr):
                f.save(os.path.join(tmp, f"{i:04d}.png"))
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", os.path.join(tmp, "%04d.png"),
                            "-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv444p", os.path.join(out, name + ".mp4")], check=True)
            shutil.rmtree(tmp)
    print("examples written to", out)


if __name__ == "__main__":
    main()
