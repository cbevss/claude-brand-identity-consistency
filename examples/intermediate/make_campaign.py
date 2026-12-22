#!/usr/bin/env python3
"""A four-ratio end-card campaign with three planted brand faults, and its manifest.

    make_campaign.py --out out          the faulty campaign
    make_campaign.py --out out --fixed  the same campaign corrected
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
import make_assets  # noqa: E402

import tokens as brand_tokens  # noqa: E402

SIZES = {"16x9": (1280, 720), "1x1": (1080, 1080), "4x5": (1080, 1350), "9x16": (1080, 1920)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Write campaign frames, mattes and campaign.manifest.json.")
    parser.add_argument("--out", required=True)
    parser.add_argument("--fixed", action="store_true", help="leave the faults out")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tokens = brand_tokens.load_valid(make_assets.TOKENS)
    shutil.copyfile(make_assets.TOKENS, out / "brand.tokens.json")
    deliverables = []
    for name, (width, height) in SIZES.items():
        options: dict = {"logo_fraction": 0.09}
        supers = ["Light that waits up", "Nimbrel"]
        motion = [{"name": "headline in", "kind": "enter", "frames": 12, "easing": "motion.ease.enter"},
                  {"name": "accent wipe", "kind": "move", "frames": 24, "easing": "motion.ease.move"}]
        if not args.fixed:
            if name == "9x16":      # logo scaled with the width of the vertical frame
                options["logo_fraction"] = 0.05
            if name == "1x1":       # offer line squeezed under the logo
                options["intruder"] = "Free delivery this week"
            if name == "4x5":       # hand-picked blue instead of the token
                options["overrides"] = {"color.tide": "#2a6fa8"}
                supers = ["Guaranteed cosiness!", "NIMBREL"]
                motion[0] = {"name": "headline in", "kind": "enter", "frames": 17, "easing": "linear"}
        frame, matte, others = make_assets.layout(tokens, width, height, **options)
        frame.save(out / f"{name}.png")
        matte.save(out / f"{name}_logo.png")
        others.save(out / f"{name}_others.png")
        deliverables.append({
            "id": name, "width": width, "height": height, "fps": 30, "endCardSeconds": 2.0,
            "supers": supers, "motion": motion,
            "frames": [{"file": f"{name}.png", "role": "endcard",
                        "logo": {"matte": f"{name}_logo.png"}, "others": f"{name}_others.png"}],
        })
    manifest = {"campaign": "Nimbrel autumn lamps", "tokens": "brand.tokens.json", "deliverables": deliverables}
    (out / "campaign.manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(deliverables)} deliverables to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
