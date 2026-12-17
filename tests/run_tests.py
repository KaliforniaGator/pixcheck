#!/usr/bin/env python3
"""pixcheck family test suite: runs every tool on the examples and checks the findings.

    python tests/run_tests.py -v
Needs Pillow; the .mp4 test also needs ffmpeg (skipped without it).
"""
import filecmp
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "examples")
REF, CAND = os.path.join(EX, "reference.png"), os.path.join(EX, "candidate.png")
TMP = tempfile.mkdtemp()


def run(tool, *args):
    out = os.path.join(TMP, f"{tool}-{abs(hash(args))}.png")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "skills", tool, "scripts", f"{tool}.py"), *args, "-o", out, "--json"],
                       capture_output=True, text=True)
    return r.returncode, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else None), r.stderr


class Shared(unittest.TestCase):
    def test_pixkit_copies_identical(self):
        canon = os.path.join(ROOT, "skills", "_shared", "pixkit.py")
        for s in ("brightnesscheck", "huecheck", "layoutcheck", "contrastcheck", "vidcheck"):
            self.assertTrue(filecmp.cmp(canon, os.path.join(ROOT, "skills", s, "scripts", "pixkit.py"), shallow=False),
                            f"{s}/scripts/pixkit.py differs from skills/_shared/pixkit.py; copy it again")

    def test_colour_maths(self):
        sys.path.insert(0, os.path.join(ROOT, "skills", "_shared"))
        import pixkit as K
        self.assertAlmostEqual(K.delta_e((50, 2.6772, -79.7751), (50, 0, -82.7485)), 2.0425, places=4)  # Sharma et al. test data
        self.assertAlmostEqual(K.contrast_ratio((119, 119, 119), (255, 255, 255)), 4.48, places=2)
        self.assertAlmostEqual(K.contrast_ratio((0, 0, 0), (255, 255, 255)), 21.0, places=2)


class Identical(unittest.TestCase):
    def test_every_tool_passes_identical_input(self):
        for tool, args, verdict in (("pixcheck", (REF, REF), "IDENTICAL"), ("brightnesscheck", (REF, REF), "IDENTICAL"),
                                    ("huecheck", (REF, REF), "IDENTICAL"), ("layoutcheck", (REF, REF), "IDENTICAL"),
                                    ("vidcheck", (os.path.join(EX, "reference-video.gif"),) * 2, "IDENTICAL")):
            code, r, err = run(tool, *args)
            self.assertEqual((code, r["verdict"]), (0, verdict), f"{tool}: {err}")

    def test_missing_file(self):
        for tool in ("brightnesscheck", "huecheck", "layoutcheck", "vidcheck"):
            code, _, _ = run(tool, REF, "nope.png")
            self.assertEqual(code, 2, tool)


class Planted(unittest.TestCase):
    def test_brightness(self):
        code, r, _ = run("brightnesscheck", REF, CAND)
        self.assertEqual((code, r["verdict"]), (1, "DIFFERENT"))
        hero = r["regions"][0]
        self.assertEqual(hero["direction"], "darker")
        self.assertLess(hero["box"][1], 120)
        self.assertGreater(hero["box"][3], 330)

    def test_hue(self):
        code, r, _ = run("huecheck", REF, CAND)
        self.assertEqual((code, r["verdict"]), (1, "DIFFERENT"))
        pairs = {(it["reference"], it["candidate"]) for it in r["items"] if it["status"] == "red"}
        self.assertIn(("#4F46E5", "#5B4FE0"), pairs)        # Sign up button
        self.assertIn(("#374151", "#A3A9B4"), pairs)        # faded body text
        self.assertIn(("#10B981", None), pairs)             # badge colour gone

    def test_layout(self):
        code, r, _ = run("layoutcheck", REF, CAND)
        self.assertEqual((code, r["verdict"]), (1, "DIFFERENT"))
        changes = [(it["status"], it["change"]) for it in r["items"]]
        self.assertIn(("red", "moved 12 px down"), changes)
        self.assertIn(("yellow", "moved 2 px right"), changes)
        self.assertTrue(any(s == "red" and c.startswith("missing") for s, c in changes))
        self.assertEqual(r["elements"]["extra"], 0)

    def test_contrast(self):
        code, r, _ = run("contrastcheck", CAND, "--ref", REF)
        self.assertEqual((code, r["verdict"]), (1, "FAILS"))
        red = [it for it in r["items"] if it["status"] == "red"]
        self.assertTrue(any(it["fg"] == "#A3A9B4" and it["ratio"] < 3 and it["reference"]["ratio"] > 9 for it in red))
        code, r, _ = run("contrastcheck", REF)
        self.assertEqual([(it["fg"], it["bg"]) for it in r["items"] if it["status"] == "red"], [("#FFFFFF", "#10B981")])

    def test_contrast_pairs(self):
        code, r, _ = run("contrastcheck", "--pair", "#000000", "#FFFFFF", "--pair", "#777777", "#FFFFFF")
        self.assertEqual([p["status"] for p in r["pairs"]], ["green", "yellow"])
        self.assertEqual(code, 1)

    def test_video_gif(self):
        code, r, _ = run("vidcheck", os.path.join(EX, "reference-video.gif"), os.path.join(EX, "candidate-video.gif"))
        self.check_video(code, r, 0.09)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_video_mp4(self):
        code, r, _ = run("vidcheck", os.path.join(EX, "reference-video.mp4"), os.path.join(EX, "candidate-video.mp4"))
        self.check_video(code, r, 0.1)
        ranges = [(it["start_s"], it["frames"]) for it in r["items"] if it["check"] == "frames" and it["status"] == "red"]
        self.assertIn((1.233, 5), ranges)   # ball missing in 5 frames
        self.assertIn((2.0, 27), ranges)    # ball turns orange at 2 s

    def check_video(self, code, r, offset_s):
        self.assertEqual((code, r["verdict"]), (1, "DIFFERENT"))
        self.assertEqual(r["compared"]["offset_frames"], 3)
        self.assertTrue(any(it["check"] == "start offset" and it["candidate"] == offset_s for it in r["items"]))


class Installer(unittest.TestCase):
    @unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "bash not available")
    def test_install_sh(self):
        d = tempfile.mkdtemp()
        try:
            r = subprocess.run(["bash", os.path.join(ROOT, "install.sh"), "--dir", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for s in ("pixcheck", "brightnesscheck", "huecheck", "layoutcheck", "contrastcheck", "vidcheck"):
                self.assertTrue(os.path.isfile(os.path.join(d, s, "SKILL.md")), s)
            self.assertFalse(os.path.exists(os.path.join(d, "_shared")))
            subprocess.run(["bash", os.path.join(ROOT, "install.sh"), "--dir", d, "--only", "vidcheck", "--uninstall"], capture_output=True)
            self.assertFalse(os.path.exists(os.path.join(d, "vidcheck")))
            self.assertTrue(os.path.exists(os.path.join(d, "huecheck")))
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
