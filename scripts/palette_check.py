#!/usr/bin/env python3
"""Check rendered frames against a brand palette using CIEDE2000.

Each evaluated pixel is classed as:
  on     within `tolerance` of a brand colour
  near   within `warn`: the wrong version of a brand colour (encoding faults)
  blend  within `tolerance` of a declared mix of two brand colours (tints, fades)
  off    anything else
An off patch of at least 0.1 % within dE00 10 of a brand colour fails on its own.
For every brand colour found, the median colour of its pixels is compared with
the token; that drift figure is what catches a whole export being shifted.

By default only flat areas are evaluated, which leaves out antialiased edges and
most photography. For graphics over footage add --mask with a graphics matte and
keep the flat scope. --scope mask judges every pixel inside the matte, edges
included: use it on lossless masters of solid shapes only, because antialiased
type and 4:2:0 chroma bleed count as wrong colours there.

    palette_check.py --tokens brand.tokens.json frame.png [more.png | spot.mp4]
        [--scope flat|all|mask] [--mask matte.png] [--overlay-dir out] [--json]

Exit code: 0 pass, 1 fail, 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

import colour
import frames
import tokens as brand_tokens

MIX_STEPS = 32
MIN_TOKEN_SHARE = 0.005
# A flat patch this large, this close to a brand colour but outside `warn`, is a
# wrong brand colour (small accents would otherwise hide under maxOffShare).
IMPOSTOR_SHARE = 0.001
IMPOSTOR_DELTA_E = 10.0


def flat_mask(rgb: np.ndarray, radius: int = 2, spread: int = 6) -> np.ndarray:
    """True where every channel varies by at most `spread` levels within `radius`."""
    lo = hi = rgb.astype(np.int16)
    for axis in (0, 1):
        low, high = lo, hi
        for step in range(1, radius + 1):
            for shift in (step, -step):
                moved_lo, moved_hi = np.roll(lo, shift, axis), np.roll(hi, shift, axis)
                # Replicate the border instead of wrapping around.
                index = [slice(None)] * 3
                index[axis] = slice(0, shift) if shift > 0 else slice(shift, None)
                moved_lo[tuple(index)] = lo[tuple(index)]
                moved_hi[tuple(index)] = hi[tuple(index)]
                low, high = np.minimum(low, moved_lo), np.maximum(high, moved_hi)
        lo, hi = low, high
    return (hi - lo).max(axis=2) <= spread


class Palette:
    def __init__(self, tokens: brand_tokens.Tokens):
        rules = tokens.rules.get("palette")
        if not rules:
            raise brand_tokens.TokenError("the token file has no brand palette rules")
        self.names = [ref.strip("{}") if ref.startswith("{") else ref for ref in rules["colours"]]
        self.rgb = np.array([tokens.srgb(ref) for ref in rules["colours"]])
        self.lab = colour.srgb_to_lab(self.rgb)
        mixes = []
        for a, b in rules.get("mixes", []):
            ca, cb = tokens.srgb(a), tokens.srgb(b)
            # Opacity in browsers and most compositors blends encoded values.
            mixes += [ca + (cb - ca) * i / MIX_STEPS for i in range(1, MIX_STEPS)]
        self.mix_lab = colour.srgb_to_lab(np.array(mixes)) if mixes else np.empty((0, 3))
        self.tolerance = float(rules.get("tolerance", 2.0))
        self.warn = float(rules.get("warn", 5.0))
        self.max_off = float(rules.get("maxOffShare", 0.01))
        self.max_share = {k.strip("{}"): float(v) for k, v in rules.get("maxShare", {}).items()}


def _nearest(lab: np.ndarray, references: np.ndarray, chunk: int = 20000):
    best = np.full(len(lab), np.inf)
    index = np.zeros(len(lab), dtype=np.int64)
    for start in range(0, len(lab), chunk):
        part = lab[start:start + chunk]
        for i, reference in enumerate(references):
            d = colour.ciede2000(part, reference)
            better = d < best[start:start + chunk]
            best[start:start + chunk][better] = d[better]
            index[start:start + chunk][better] = i
    return best, index


def evaluate(rgb: np.ndarray, palette: Palette, scope: str = "flat", mask: np.ndarray | None = None,
             radius: int = 2) -> dict:
    """Report on one frame. The returned dict also holds `classes`, a per-pixel array."""
    if mask is not None and mask.shape != rgb.shape[:2]:
        raise ValueError(f"the mask is {mask.shape[1]}x{mask.shape[0]}, "
                         f"the frame is {rgb.shape[1]}x{rgb.shape[0]}")
    if scope == "mask":
        if mask is None:
            raise ValueError("--scope mask needs --mask")
        chosen = mask > 0.99
    elif scope == "flat":
        chosen = flat_mask(rgb, radius)
        if mask is not None:
            chosen &= mask > 0.5
    else:
        chosen = np.ones(rgb.shape[:2], dtype=bool) if mask is None else mask > 0.5
    pixels = rgb[chosen].astype(np.int64)
    total = len(pixels)
    if total == 0:
        raise ValueError("no pixels to evaluate (is the frame all texture, or the mask empty?)")
    codes = pixels[:, 0] << 16 | pixels[:, 1] << 8 | pixels[:, 2]
    unique, inverse, counts = np.unique(codes, return_inverse=True, return_counts=True)
    colours = np.stack([unique >> 16, unique >> 8 & 255, unique & 255], axis=1)
    lab = colour.rgb8_to_lab(colours)
    solid, which = _nearest(lab, palette.lab)
    mix = _nearest(lab, palette.mix_lab)[0] if len(palette.mix_lab) else np.full(len(lab), np.inf)
    klass = np.full(len(unique), 3, dtype=np.uint8)           # off
    klass[mix <= palette.tolerance] = 2                        # blend
    klass[solid <= palette.warn] = 1                           # near beats blend
    klass[solid <= palette.tolerance] = 0                      # on

    share = lambda selector: float(counts[selector].sum() / total)  # noqa: E731
    result: dict = {
        "evaluated_fraction": round(total / (rgb.shape[0] * rgb.shape[1]), 4),
        "shares": {name: round(share(klass == i), 4) for i, name in enumerate(("on", "near", "blend", "off"))},
        "colours": {}, "off_clusters": [], "failures": [], "warnings": [],
    }
    for i, name in enumerate(palette.names):
        member = (which == i) & (solid <= palette.warn)
        amount = share(member)
        if amount < MIN_TOKEN_SHARE:
            continue
        median = []
        for channel in range(3):
            order = np.argsort(colours[member, channel])
            running = np.cumsum(counts[member][order])
            median.append(colours[member, channel][order][np.searchsorted(running, running[-1] / 2)])
        drift = float(colour.ciede2000(colour.rgb8_to_lab(median), palette.lab[i]))
        entry = {"share": round(amount, 4), "expected": colour.to_hex(palette.rgb[i]),
                 "observed": colour.to_hex(np.array(median) / 255), "drift": round(drift, 2)}
        if drift > palette.tolerance:
            found = colour.diagnose(entry["expected"], entry["observed"])["matches"]
            entry["likely_causes"] = [m["cause"] for m in found[:3]]
            hint = f"; likely {entry['likely_causes'][0]}" if found else ""
            result["failures"].append(f"{name} rendered as {entry['observed']} not {entry['expected']} "
                                      f"(dE00 {drift:.1f}){hint}")
        result["colours"][name] = entry
        if name in palette.max_share and amount > palette.max_share[name]:
            result["failures"].append(f"{name} covers {amount:.1%}, above its {palette.max_share[name]:.0%} limit")

    off = klass == 3
    if off.any():
        bins = colours[off] >> 4
        keys = bins[:, 0] << 8 | bins[:, 1] << 4 | bins[:, 2]
        for key in np.unique(keys):
            member = keys == key
            weight = counts[off][member]
            mean = (colours[off][member] * weight[:, None]).sum(axis=0) / weight.sum()
            d = colour.ciede2000(colour.rgb8_to_lab(mean), palette.lab)
            result["off_clusters"].append({"colour": colour.to_hex(mean / 255),
                                           "share": round(float(weight.sum() / total), 4),
                                           "nearest": palette.names[int(d.argmin())], "delta_e": round(float(d.min()), 1)})
        result["off_clusters"] = sorted(result["off_clusters"], key=lambda c: (-c["share"], c["colour"]))
    for cluster in result["off_clusters"]:
        if cluster["share"] >= IMPOSTOR_SHARE and cluster["delta_e"] <= IMPOSTOR_DELTA_E:
            token = colour.to_hex(palette.rgb[palette.names.index(cluster["nearest"])])
            found = colour.diagnose(token, cluster["colour"])["matches"]
            cluster["likely_causes"] = [m["cause"] for m in found[:3]]
            hint = f"; likely {found[0]['cause']}" if found else ""
            result["failures"].append(f"{cluster['colour']} ({cluster['share']:.2%}) looks like a wrong "
                                      f"{cluster['nearest']} (dE00 {cluster['delta_e']}){hint}")
    result["off_clusters"] = result["off_clusters"][:5]
    if result["shares"]["off"] > palette.max_off:
        result["failures"].append(f"off-palette share {result['shares']['off']:.1%} exceeds {palette.max_off:.1%}")
    if result["shares"]["near"] > 0.02:
        result["warnings"].append(f"{result['shares']['near']:.1%} of pixels are near-misses of brand colours")
    result["pass"] = not result["failures"]

    classes = np.full(rgb.shape[:2], 255, dtype=np.uint8)     # 255 = not evaluated
    classes[chosen] = klass[inverse.reshape(-1)]
    result["classes"] = classes
    return result


def overlay(rgb: np.ndarray, classes: np.ndarray) -> np.ndarray:
    """Dim grey frame with off-palette pixels magenta and near-misses yellow."""
    grey = rgb @ np.array([0.2126, 0.7152, 0.0722])
    out = np.repeat((grey * 0.55 + 20)[..., None], 3, axis=2).astype(np.uint8)
    keep = classes == 0
    out[keep] = rgb[keep]
    out[classes == 1] = (255, 214, 0)
    out[classes == 3] = (255, 0, 200)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CIEDE2000 palette compliance of rendered frames or video.")
    parser.add_argument("inputs", nargs="+", help="image files and/or videos")
    parser.add_argument("--tokens", required=True)
    parser.add_argument("--scope", choices=["flat", "all", "mask"], default="flat")
    parser.add_argument("--mask", help="graphics matte: alpha or white marks pixels to judge")
    parser.add_argument("--radius", type=int, default=2, help="flatness neighbourhood radius in pixels")
    parser.add_argument("--every", type=float, default=1.0, help="video sampling interval in seconds")
    parser.add_argument("--matrix", choices=["bt601", "bt709", "bt2020"])
    parser.add_argument("--overlay-dir", help="write a PNG per frame marking off and near pixels")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        palette = Palette(brand_tokens.load_valid(args.tokens))
        mask = frames.load_matte(args.mask) if args.mask else None
        report = []
        with tempfile.TemporaryDirectory() as scratch:
            work: list[tuple[Path, list[str], float | None]] = []
            written: set[str] = set()
            for item in map(Path, args.inputs):
                if item.suffix.lower() in frames.VIDEO_SUFFIXES:
                    found, notes = frames.extract(item, Path(scratch) / str(len(work)), args.every, args.matrix)
                    work += [(f, notes, round(i * args.every, 3)) for i, f in enumerate(found)]
                else:
                    work.append((item, [], None))
            for path, notes, seconds in work:
                rgb = frames.load_rgb(path)
                result = evaluate(rgb, palette, args.scope, mask, args.radius)
                classes = result.pop("classes")
                if args.overlay_dir:
                    target = Path(args.overlay_dir)
                    target.mkdir(parents=True, exist_ok=True)
                    name, copy = f"{path.stem}_palette.png", 2
                    while name in written:      # two inputs from different folders may share a name
                        name, copy = f"{path.stem}_palette_{copy}.png", copy + 1
                    written.add(name)
                    frames.pillow().fromarray(overlay(rgb, classes)).save(target / name)
                result["warnings"] += notes
                report.append({"frame": path.name, **({"seconds": seconds} if seconds is not None else {}), **result})
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    passed = all(r["pass"] for r in report)
    if args.json:
        print(json.dumps({"pass": passed, "frames": report}, indent=2))
    else:
        for r in report:
            s = r["shares"]
            at = f" at {r['seconds']:g} s" if "seconds" in r else ""
            print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['frame']}{at}  on {s['on']:.1%}  near {s['near']:.1%}  "
                  f"blend {s['blend']:.1%}  off {s['off']:.1%}  (judged {r['evaluated_fraction']:.0%} of frame)")
            for line in r["failures"]:
                print("      fail:", line)
            for line in r["warnings"]:
                print("      warn:", line)
            for c in r["off_clusters"][:3] if not r["pass"] else []:
                print(f"      off:  {c['colour']} {c['share']:.1%} (nearest {c['nearest']}, dE00 {c['delta_e']})")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
