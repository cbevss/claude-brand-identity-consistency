#!/usr/bin/env python3
"""Build the images in assets/previews from this repository's checkers and renders.

    make_previews.py campaign    intermediate example's contact sheet and a palette overlay
    make_previews.py delivery    needs the advanced example's out/ directory (steps 1 to 4)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "examples" / "shared"))
PREVIEWS = ROOT / "assets" / "previews"

import campaign_report  # noqa: E402
import colour  # noqa: E402
import frames  # noqa: E402
import palette_check  # noqa: E402
import tokens as brand_tokens  # noqa: E402


def caption(draw, xy, text, size=16, fill=(235, 235, 235)):
    draw.text(xy, text, font=ImageFont.load_default(size), fill=fill)


def campaign() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        for script, folder in (("intermediate/make_campaign.py", "campaign"), ("basic/make_frames.py", "basic")):
            subprocess.run([sys.executable, str(ROOT / "examples" / script), "--out", str(work / folder)], check=True)
        report, sheet = campaign_report.build(work / "campaign" / "campaign.manifest.json")
        campaign_report.contact_sheet(sheet, PREVIEWS / "campaign_sheet.png", across=report["across"])

        tokens = brand_tokens.load_valid(ROOT / "templates" / "brand.tokens.json")
        rgb = frames.load_rgb(work / "basic" / "wrong_blue.png")
        result = palette_check.evaluate(rgb, palette_check.Palette(tokens))
        marked = palette_check.overlay(rgb, result["classes"])
        out = Image.new("RGB", (960, 300), (24, 24, 24))
        for i, panel in enumerate((rgb, marked)):
            out.paste(Image.fromarray(panel).resize((480, 270), Image.LANCZOS), (i * 480, 0))
        tide = result["colours"]["color.tide"]
        draw = ImageDraw.Draw(out)
        caption(draw, (10, 276), "input: looks fine by eye")
        caption(draw, (490, 276), f"yellow = near miss: {tide['observed']} for {tide['expected']}, "
                                  f"dE00 {tide['drift']}")
        out.save(PREVIEWS / "palette_overlay.png", optimize=True)


def delivery() -> None:
    out_dir = ROOT / "examples" / "advanced" / "out"
    results = json.loads((out_dir / "results.json").read_text(encoding="utf-8"))
    tokens = brand_tokens.load_valid(ROOT / "templates" / "brand.tokens.json")
    panels = [
        ("Blender, Standard view", out_dir / "blender" / "card_standard.png", "color.ink",
         results["blender"]["card_standard"]),
        ("Blender, AgX view", out_dir / "blender" / "card_agx.png", "color.ink", results["blender"]["card_agx"]),
        ("H.264, BT.709 converted and tagged", out_dir / "video" / "bt709_tagged" / "bt709_tagged_0001.png",
         "color.tide", results["video"]["bt709_tagged"]),
        ("H.264, untagged default conversion", out_dir / "video" / "untagged_default" / "untagged_default_0001.png",
         "color.tide", results["video"]["untagged_default"]),
    ]
    sheet = Image.new("RGB", (960, 640), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for i, (title, path, name, result) in enumerate(panels):
        x, y = (i % 2) * 480, (i // 2) * 320
        sheet.paste(Image.open(path).convert("RGB").resize((480, 270), Image.LANCZOS), (x, y))
        entry = result["colours"][name]
        caption(draw, (x + 8, y + 274), f"{title}: {'PASS' if result['pass'] else 'FAIL'}", 17,
                (130, 230, 150) if result["pass"] else (255, 120, 110))
        caption(draw, (x + 8, y + 296), f"{name[6:]} {entry['expected']} came out {entry['observed']}, "
                                        f"dE00 {colour.delta_e_hex(entry['expected'], entry['observed']):.2f}", 15)
    sheet.save(PREVIEWS / "delivery_faults.png", optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Regenerate the README preview images.")
    parser.add_argument("which", choices=["campaign", "delivery"])
    args = parser.parse_args()
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    {"campaign": campaign, "delivery": delivery}[args.which]()
    print(f"previews written to {PREVIEWS.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
