---
name: vidcheck
description: Compare a video or animation (MP4, MOV, WebM, GIF, APNG, WebP...) with a reference, frame by frame. Detects a late or early start, pairs frames in time, compares every pixel, and reports time ranges ("1.23 s - 1.40 s: different") plus format differences (resolution, frame rate, duration, frame count, audio). Green = identical frame, yellow = small differences, red = visibly different or missing frame. Writes a timeline and the worst frames side by side. Use it for renders, animations, screen recordings, video edits and generated video.
---

# vidcheck

`scripts/vidcheck.py` compares moving images. It needs Python 3.8+ and Pillow (the installer sets it up); video files also need ffmpeg and ffprobe (GIF/APNG/WebP work without them).

| Colour | Frame |
|--------|-------|
| Green | Identical to the reference frame |
| Yellow | Small differences only: red pixels under `--frame-red-pct` (default 0.5%) |
| Red | Visibly different, or the frame exists in only one video |

Pixels are compared as in pixcheck: largest channel difference, similar up to `--tolerance` (default 32).

## Workflow

1. Run:
   ```bash
   python scripts/vidcheck.py reference.mp4 candidate.mp4
   ```
   Paths are relative to this skill's folder; use the absolute path to the script when working elsewhere.
2. Read the format lines first: a different resolution, frame rate or duration often explains everything else.
3. "start offset": the candidate starts late or early. Frames are compared with the offset applied; fix the start (trim or pad) first.
4. Each time range says when frames differ and how much. Open `<candidate>.frame1.png` etc. (reference, candidate and pixel diff at the worst moments) and `<candidate>.timeline.png` (one stripe per frame, red-pixel graph below).
5. Fix and re-run. Report the verdict, frame counts and time ranges as printed.

## Options

| Flag | Effect |
|------|--------|
| `-t N` | Channel difference still counted as similar (default 32) |
| `--frame-red-pct P` | A frame with more red pixels than P% is red (default 0.5) |
| `--fps N` | Compare at this frame rate (default: the reference's) |
| `--max-frames N` | Cap on compared frames; the frame rate is lowered for long videos (default 1800) |
| `--max-width N` | Compare at most this wide (default 640; 0 = full size) |
| `--max-shift S` | Search a start offset of up to S seconds (default 2; 0 = off) |
| `--worst N` | How many worst frames to write (default 3) |
| `-o PATH`, `--top N` | Timeline path / time ranges to list |
| `--allow-similar` | Pass (exit 0) when nothing is red |
| `--json` | Full report |

Verdicts: `IDENTICAL` (exit 0), `NEAR_MATCH` (no red; exit 1, or 0 with `--allow-similar`), `DIFFERENT` (exit 1). Exit 2 = error (file missing, ffmpeg missing for a video file).

## Limits

- Audio is not compared, only whether it is present.
- Two encodes of the same frames differ slightly (compression): expect yellow, raise `--tolerance` or `--frame-red-pct` for lossy formats.
- Frames are compared scaled to `--max-width`; use `--max-width 0` for full-resolution exactness.
