# pixcheck

**Pixel-by-pixel visual comparison for AI agents.** Give it a reference image and the thing you built; it checks every single pixel and tells you exactly where they differ.

```
🟩 green   exactly identical
🟨 yellow  similar, but not the same
🟥 red     different
```

pixcheck is packaged as an [Agent Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview), so coding, design or image agents can use it to check their own work against the reference a user provided.

## For AI agents

Point your agent at this repo and say:

> Use this skill to perform visual comparisons of the reference and your work: https://github.com/KaliforniaGator/pixcheck

The agent reads [`SKILL.md`](SKILL.md) for instructions.

### Install as a Claude Code skill

```bash
git clone https://github.com/KaliforniaGator/pixcheck ~/.claude/skills/pixcheck
pip install pillow
```

## For humans

```bash
pip install pillow
python scripts/pixcheck.py reference.png candidate.png --sheet
```

```
pixcheck DIFFERENT  (FAIL)
  reference  reference.png  400x300
  candidate  candidate.png  400x300
  green        112,350   93.6250%  exact
  yellow         3,250    2.7083%  similar (delta 1-32)
  red            4,400    3.6667%  different
  channel delta: max 255, mean 2.6...
  red region bbox (x0,y0,x1,y1): (200, 150, 300, 200)
  hotspots (8x8 grid, worst first):
    cell (4, 4) box (200, 150, 250, 187): red 100.0%, yellow 0.0%
    ...
  diff map: candidate.diff.png
  sheet:    candidate.diff.sheet.png
```

Outputs:
- `candidate.diff.png`: the green/yellow/red map, same size as the images
- `candidate.diff.sheet.png` (with `--sheet`): reference, candidate and diff side by side

See [`SKILL.md`](SKILL.md) for every option, the JSON report format, and how to read the results.

## How it works

For each pixel, pixcheck takes the largest absolute difference across the R, G, B and A channels (0–255):

- `0`: **green**. Bit-for-bit identical.
- `1` to tolerance (default `32`): **yellow**.
- above tolerance: **red**. Pixels that exist in only one image (size mismatch) are also red.

The comparison runs in Pillow's C code, so even 4K images take well under a second. Pillow is the only dependency.

Exit codes: `0` pass, `1` differences, `2` error. That makes it usable in CI and scripts.

## License

MIT
