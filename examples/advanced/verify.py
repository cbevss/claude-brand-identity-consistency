#!/usr/bin/env python3
"""Step 4: check the Remotion campaign, the Blender cards and an FFmpeg round trip.

    verify.py                  needs out/stills, out/mattes (step 2)
    verify.py --skip-video     without FFmpeg

Blender cards in out/blender are checked when present (step 3).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
import make_assets  # noqa: E402

import campaign_report  # noqa: E402
import frames  # noqa: E402
import logo_check  # noqa: E402
import palette_check  # noqa: E402
import tokens as brand_tokens  # noqa: E402

OUT = HERE / "out"
ENCODES = {
    # What a bare "PNG to MP4" command does: swscale converts with BT.601 and writes no tag.
    "untagged_default": ["-vf", "format=yuv420p"],
    "bt709_tagged": ["-vf", "scale=out_color_matrix=bt709:out_range=limited:flags=accurate_rnd+full_chroma_int,"
                            "format=yuv420p,"
                            "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"],
}


def campaign() -> dict:
    cut = json.loads((HERE / "remotion" / "src" / "motion.json").read_text(encoding="utf-8"))
    shutil.copyfile(make_assets.TOKENS, OUT / "brand.tokens.json")
    deliverables = []
    for name in ("16x9", "1x1", "4x5", "9x16"):
        width, height = frames.load_rgb(OUT / "stills" / f"{name}.png").shape[1::-1]
        deliverables.append({
            "id": name, "width": int(width), "height": int(height), "fps": cut["fps"], "endCardSeconds": 2.0,
            "supers": cut["supers"], "motion": cut["motion"],
            "frames": [{"file": f"stills/{name}.png", "role": "endcard",
                        "logo": {"matte": f"mattes/{name}_logo.png"}, "others": f"mattes/{name}_others.png"}],
        })
    manifest = OUT / "campaign.manifest.json"
    manifest.write_text(json.dumps({"campaign": "Nimbrel end cards (Remotion)", "tokens": "brand.tokens.json",
                                    "deliverables": deliverables}, indent=2) + "\n", encoding="utf-8")
    report, sheet = campaign_report.build(manifest)
    target = OUT / "report"
    target.mkdir(exist_ok=True)
    (target / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (target / "report.md").write_text(campaign_report.markdown(report), encoding="utf-8")
    campaign_report.contact_sheet(sheet, target / "sheet.png", across=report["across"])
    return report


def blender_cards(tokens, palette) -> dict:
    out = {}
    for card in sorted((OUT / "blender").glob("card_*.png")):
        rgb = frames.load_rgb(card)
        result = palette_check.evaluate(rgb, palette)
        result.pop("classes")
        entry = {"pass": result["pass"], "shares": result["shares"], "colours": result["colours"]}
        matte = OUT / "blender" / "logo_matte.png"
        if matte.exists():
            entry["logo_pass"] = logo_check.run(card, tokens, matte=str(matte))["pass"]
        out[card.stem] = entry
    return out


def video(tokens, palette) -> dict:
    out = {}
    target = OUT / "video"
    target.mkdir(exist_ok=True)
    for name, arguments in ENCODES.items():
        mp4 = target / f"{name}.mp4"
        subprocess.run([frames.find_tool("ffmpeg"), "-v", "error", "-y", "-loop", "1", "-framerate", "30",
                        "-i", str(OUT / "stills" / "16x9.png"), "-t", "1", *arguments,
                        "-c:v", "libx264", "-crf", "12", str(mp4)], check=True)
        info = frames.probe(mp4)
        # Decode as an HD player would: untagged 720p is read as BT.709.
        files, notes = frames.extract(mp4, target / name, every=1.0)
        result = palette_check.evaluate(frames.load_rgb(files[0]), palette)
        result.pop("classes")
        out[name] = {"tag": info.get("color_space", "none"), "pass": result["pass"], "notes": notes,
                     "colours": result["colours"], "failures": result["failures"]}
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the advanced example's renders.")
    parser.add_argument("--skip-video", action="store_true")
    args = parser.parse_args()
    if not (OUT / "stills" / "16x9.png").exists():
        print("error: run prepare.py and then the Remotion stills first", file=sys.stderr)
        return 2
    tokens = brand_tokens.load_valid(make_assets.TOKENS)
    palette = palette_check.Palette(tokens)
    report = campaign()
    results = {"remotion_campaign_pass": report["pass"], "blender": blender_cards(tokens, palette)}
    if not args.skip_video:
        results["video"] = video(tokens, palette)
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(campaign_report.markdown(report))
    for name, card in results["blender"].items():
        drift = {k: v["drift"] for k, v in card["colours"].items()}
        print(f"blender {name}: {'PASS' if card['pass'] else 'FAIL'}  drift {drift}")
    for name, item in results.get("video", {}).items():
        drift = {k: v["drift"] for k, v in item["colours"].items()}
        print(f"video {name} (tag {item['tag']}): {'PASS' if item['pass'] else 'FAIL'}  drift {drift}")
        for line in item["failures"]:
            print("      ", line)
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
