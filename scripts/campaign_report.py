#!/usr/bin/env python3
"""Check every deliverable of a campaign and compare them with each other.

The manifest (see templates/campaign.manifest.json) lists deliverables with their
key frames, logo and layer mattes, supers, motion and end-card length. Paths are
relative to the manifest. A frame's "file" may be a still, or the delivered video
together with "time" in seconds; use the video for sign-off. Written to --out: report.json, report.md and sheet.png,
a contact sheet with the logo box (green pass, red fail) and clear zone drawn.

    campaign_report.py campaign.manifest.json --out out/report

Exit code: 0 everything passes, 1 something fails, 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

import colour
import frames
import logo_check
import motion_tone_check
import palette_check
import tokens as brand_tokens


def build(manifest_path) -> tuple[dict, list[dict]]:
    """Return (report, sheet entries)."""
    manifest_path = Path(manifest_path)
    base = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    tokens = brand_tokens.load_valid(base / manifest["tokens"])
    palette = palette_check.Palette(tokens)
    consistency = tokens.rules.get("consistency", {})
    path = lambda name: str(base / name) if name else None  # noqa: E731
    deliverables, sheet = [], []
    ids = [d["id"] for d in manifest["deliverables"]]
    if len(ids) != len(set(ids)) or not ids:
        raise ValueError("deliverables need unique ids")

    for item in manifest["deliverables"]:
        entry = {"id": item["id"], "size": f"{item['width']}x{item['height']}", "frames": [], "failures": [],
                 "warnings": []}
        end_logo = None
        for frame in item["frames"]:
            source = base / frame["file"]
            label = f"{frame['file']} at {frame['time']:g} s" if "time" in frame else frame["file"]
            notes: list[str] = []
            if source.suffix.lower() in frames.VIDEO_SUFFIXES:
                if "time" not in frame:
                    raise ValueError(f"{frame['file']}: a video frame needs \"time\" in seconds")
                rgb, notes = frames.grab(source, frame["time"])
            else:
                rgb = frames.load_rgb(source)
            if (rgb.shape[1], rgb.shape[0]) != (item["width"], item["height"]):
                entry["failures"].append(f"{label}: is {rgb.shape[1]}x{rgb.shape[0]}, "
                                         f"deliverable is {entry['size']}")
            mask = frames.load_matte(path(frame["mask"])) if frame.get("mask") else None
            pal = palette_check.evaluate(rgb, palette, frame.get("scope", "flat"), mask)
            pal.pop("classes")
            pal["warnings"] += notes
            entry["warnings"] += [f"{label}: {w}" for w in pal["warnings"]]
            record = {"file": label, "role": frame.get("role", "shot"), "palette": pal}
            entry["failures"] += [f"{label}: {f}" for f in pal["failures"]]
            logo = frame.get("logo")
            if logo:
                result = logo_check.run(
                    rgb, tokens, path(logo.get("matte")), logo.get("box"), path(logo.get("template")),
                    path(frame.get("others")), frame.get("otherBoxes", []))
                record["logo"] = result
                entry["failures"] += [f"{label}: logo {c['check']} = {c['value']} (limit {c['limit']})"
                                      for c in result["checks"] if not c["pass"]]
                if record["role"] == "endcard":
                    end_logo = result
            elif record["role"] == "endcard":
                entry["failures"].append(f"{label}: end card declares no logo to check")
            entry["frames"].append(record)
            sheet.append({"id": item["id"], "rgb": rgb, "logo": record.get("logo"),
                          "pass": not pal["failures"] and (not logo or record["logo"]["pass"])})
        entry["end_logo_height"] = end_logo.get("height_of_short_edge") if end_logo else None
        entry["end_logo_position"] = end_logo.get("position") if end_logo else None
        entry["failures"] += motion_tone_check.check_motion(item.get("motion", []), item.get("fps"), tokens)
        entry["failures"] += motion_tone_check.check_voice(item.get("supers", []), tokens)
        seconds = item.get("endCardSeconds")
        limits = consistency.get("endCardSeconds")
        if limits:
            if seconds is None:
                entry["failures"].append("endCardSeconds is not stated")
            elif not limits["min"] <= seconds <= limits["max"]:
                entry["failures"].append(f"end card holds {seconds} s, brand range {limits['min']} to {limits['max']} s")
        entry["end_card_seconds"] = seconds
        deliverables.append(entry)

    across: list[dict] = []
    heights = {d["id"]: d["end_logo_height"] for d in deliverables if d["end_logo_height"]}
    if len(heights) > 1:
        spread = max(heights.values()) / min(heights.values()) - 1
        limit = consistency.get("logoHeightSpread", 0.25)
        across.append({"check": "end-card logo height (share of short edge), max over min", "value": round(spread, 3),
                       "limit": limit, "pass": spread <= limit, "detail": heights})
    drift_limit = consistency.get("maxColourDrift", 2.0)
    for name in palette.names:
        seen = {}
        for d in deliverables:
            values = [f["palette"]["colours"][name] for f in d["frames"] if name in f["palette"]["colours"]]
            if values:
                seen[d["id"]] = max(values, key=lambda v: v["share"])["observed"]
        if len(seen) < 2:
            continue
        labs = np.array([colour.rgb8_to_lab(colour.parse_hex(v)) for v in seen.values()])
        worst = float(max(colour.ciede2000(a, labs).max() for a in labs))
        across.append({"check": f"{name} between deliverables (dE00)", "value": round(worst, 2),
                       "limit": drift_limit, "pass": worst <= drift_limit, "detail": seen})
    report = {
        "campaign": manifest.get("campaign", manifest_path.stem),
        "brand": tokens.rules.get("name", ""),
        "pass": not any(d["failures"] for d in deliverables) and all(c["pass"] for c in across),
        "deliverables": deliverables, "across": across,
    }
    return report, sheet


def markdown(report: dict) -> str:
    lines = [f"# Brand consistency: {report['campaign']}", "",
             f"Overall: **{'PASS' if report['pass'] else 'FAIL'}**", "",
             "| Deliverable | Size | End logo (% short edge) | Position | End card (s) | Failures |",
             "|---|---|---|---|---|---|"]
    for d in report["deliverables"]:
        height = f"{d['end_logo_height'] * 100:.1f}" if d["end_logo_height"] else "-"
        lines.append(f"| {d['id']} | {d['size']} | {height} | {d['end_logo_position'] or '-'} | "
                     f"{d['end_card_seconds'] if d['end_card_seconds'] is not None else '-'} | {len(d['failures'])} |")
    lines += ["", "## Across deliverables", "", "| Check | Value | Limit | Result |", "|---|---|---|---|"]
    lines += [f"| {c['check']} | {c['value']} | {c['limit']} | {'pass' if c['pass'] else 'FAIL'} |"
              for c in report["across"]] or ["| not enough deliverables to compare | - | - | - |"]
    for d in report["deliverables"]:
        if d["failures"]:
            lines += ["", f"## {d['id']}", ""] + [f"- {f}" for f in d["failures"]]
        if d["warnings"]:
            lines += ["", f"## {d['id']}: warnings", ""] + [f"- {w}" for w in d["warnings"]]
    return "\n".join(lines) + "\n"


def contact_sheet(entries: list[dict], out_path, cell: int = 240, across=()) -> None:
    Image = frames.pillow()
    from PIL import ImageDraw, ImageFont
    columns = min(4, len(entries))
    rows = (len(entries) + columns - 1) // columns
    label = 26
    failed = [c for c in across if not c["pass"]]
    footer = label * len(failed)
    sheet = Image.new("RGB", (max(columns * cell, 640 if failed else 0), rows * (cell + label) + footer), (32, 32, 32))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(15)
    for i, entry in enumerate(entries):
        image = Image.fromarray(entry["rgb"])
        scale = min((cell - 12) / image.width, (cell - 12) / image.height)
        image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
        left = (i % columns) * cell + (cell - image.width) // 2
        top = (i // columns) * (cell + label) + (cell - image.height) // 2
        sheet.paste(image, (left, top))
        logo = entry["logo"]
        if logo and logo.get("box"):
            tint = (60, 220, 90) if logo["pass"] else (255, 70, 60)
            for key, width in (("box", 2), ("clear_zone", 1)):
                x, y, w, h = (v * scale for v in logo[key])
                draw.rectangle([left + x, top + y, left + x + w, top + y + h], outline=tint, width=width)
        text = f"{entry['id']}: {'PASS' if entry['pass'] else 'FAIL'}"
        draw.text(((i % columns) * cell + 8, (i // columns) * (cell + label) + cell + 3), text,
                  font=font, fill=(130, 230, 150) if entry["pass"] else (255, 120, 110))
    for i, c in enumerate(failed):
        draw.text((8, rows * (cell + label) + i * label + 3),
                  f"ACROSS DELIVERABLES FAIL: {c['check']}: {c['value']} (limit {c['limit']})",
                  font=font, fill=(255, 120, 110))
    sheet.save(out_path, optimize=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Brand consistency report across a campaign's deliverables.")
    parser.add_argument("manifest")
    parser.add_argument("--out", required=True, help="directory for report.json, report.md and sheet.png")
    args = parser.parse_args(argv)
    try:
        report, sheet = build(args.manifest)
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (out / "report.md").write_text(markdown(report), encoding="utf-8")
        contact_sheet(sheet, out / "sheet.png", across=report["across"])
    except KeyError as problem:
        print(f"error: manifest is missing {problem}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(markdown(report))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
