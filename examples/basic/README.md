# Basic: one wrong blue

Demonstrates a palette failure that is hard to see by eye: the brand blue as it comes out when BT.709 video is decoded with the BT.601 matrix.

Run from the skill root:

```bash
python examples/basic/make_frames.py --out out/basic
python scripts/palette_check.py --tokens templates/brand.tokens.json out/basic/good.png out/basic/wrong_blue.png --overlay-dir out/basic/overlay
python scripts/logo_check.py out/basic/good.png --tokens templates/brand.tokens.json --matte out/basic/good_logo.png --others out/basic/good_others.png --viewport-width 390
```

Expected: `good.png` passes. `wrong_blue.png` fails with `color.tide rendered as #267689 not #1f6f8b (dE00 4.5); likely BT.709 video decoded with the BT.601 matrix`, and the command exits 1. The logo check passes, with the logo 49 px high (about 20 pt on a 390 pt wide display).

Status: Tested with Python 3.13.14, numpy 2.5.5, Pillow 13.0.0.
