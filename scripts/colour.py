#!/usr/bin/env python3
"""Colour maths for brand checks: sRGB, XYZ (D65), CIELAB, CIEDE2000, WCAG contrast.

CIELAB here is referred to the D65 white of sRGB (no chromatic adaptation), so
a pixel and a brand token are compared on the same basis. CSS lab() uses D50;
values written that way are adapted before comparison (see lab_d50_to_xyz_d65).

Command line:
    colour.py lab "#1F6F8B"
    colour.py delta "#1F6F8B" "#1D6E86"
    colour.py contrast "#F4EFE6" "#1F6F8B"
    colour.py diagnose --expected "#E2574C" --observed "#E5654E"
"""
from __future__ import annotations

import argparse
import json
import math
import sys

import numpy as np

# Exact rationals from CSS Color 4 sample code (linear sRGB to XYZ, D65).
SRGB_TO_XYZ = np.array([
    [506752 / 1228815, 87881 / 245763, 12673 / 70218],
    [87098 / 409605, 175762 / 245763, 12673 / 175545],
    [7918 / 409605, 87881 / 737289, 1001167 / 1053270],
])
XYZ_TO_SRGB = np.linalg.inv(SRGB_TO_XYZ)
P3_TO_XYZ = np.array([
    [608311 / 1250200, 189793 / 714400, 198249 / 1000160],
    [35783 / 156275, 247089 / 357200, 198249 / 2500400],
    [0.0, 32229 / 714400, 5220557 / 5000800],
])
D65 = np.array([0.3127 / 0.3290, 1.0, (1.0 - 0.3127 - 0.3290) / 0.3290])
D50 = np.array([0.3457 / 0.3585, 1.0, (1.0 - 0.3457 - 0.3585) / 0.3585])
# Bradford adaptation D50 -> D65 (CSS Color 4).
D50_TO_D65 = np.array([
    [0.955473421488075, -0.02309845494876471, 0.06325924320057072],
    [-0.0283697093338637, 1.0099953980813041, 0.021041441191917323],
    [0.012314014864481998, -0.020507649298898964, 1.330365926242124],
])


def parse_hex(text: str) -> tuple[int, int, int]:
    """'#RRGGBB' or '#RGB' (hash optional) to 8-bit integers."""
    value = text.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if len(value) != 6 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise ValueError(f"not a 6 digit hex colour: {text!r}")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def to_hex(rgb) -> str:
    """Encoded sRGB in 0..1 to '#rrggbb', clipped to gamut."""
    return "#" + "".join(f"{int(round(min(max(float(c), 0.0), 1.0) * 255)):02x}" for c in rgb)


def srgb_to_linear(v):
    v = np.asarray(v, dtype=np.float64)
    a = np.abs(v)
    return np.where(a <= 0.04045, v / 12.92, np.sign(v) * ((a + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(v):
    v = np.asarray(v, dtype=np.float64)
    a = np.abs(v)
    return np.where(a <= 0.0031308, 12.92 * v, np.sign(v) * (1.055 * a ** (1 / 2.4) - 0.055))


def xyz_to_lab(xyz, white=D65):
    t = np.asarray(xyz, dtype=np.float64) / white
    eps, kappa = 216 / 24389, 24389 / 27
    f = np.where(t > eps, np.cbrt(t), (kappa * t + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def lab_to_xyz(lab, white=D65):
    lab = np.asarray(lab, dtype=np.float64)
    eps, kappa = 216 / 24389, 24389 / 27
    fy = (lab[..., 0] + 16) / 116
    fx = fy + lab[..., 1] / 500
    fz = fy - lab[..., 2] / 200
    x = np.where(fx ** 3 > eps, fx ** 3, (116 * fx - 16) / kappa)
    y = np.where(lab[..., 0] > kappa * eps, fy ** 3, lab[..., 0] / kappa)
    z = np.where(fz ** 3 > eps, fz ** 3, (116 * fz - 16) / kappa)
    return np.stack([x, y, z], axis=-1) * white


def lab_d50_to_xyz_d65(lab):
    return lab_to_xyz(lab, D50) @ D50_TO_D65.T


def srgb_to_lab(rgb):
    """Encoded sRGB in 0..1, shape (..., 3), to CIELAB (D65)."""
    return xyz_to_lab(srgb_to_linear(rgb) @ SRGB_TO_XYZ.T)


def rgb8_to_lab(rgb8):
    return srgb_to_lab(np.asarray(rgb8, dtype=np.float64) / 255.0)


def ciede2000(lab1, lab2, kl: float = 1.0, kc: float = 1.0, kh: float = 1.0):
    """CIEDE2000 difference, broadcasting over leading dimensions.

    Follows Sharma, Wu and Dalal (2005), equations 2-22, including their
    handling of zero chroma and of the mean hue.
    """
    lab1, lab2 = np.broadcast_arrays(np.asarray(lab1, dtype=np.float64), np.asarray(lab2, dtype=np.float64))
    L1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    L2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]
    cbar = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    c7 = cbar ** 7
    g = 0.5 * (1 - np.sqrt(c7 / (c7 + 25.0 ** 7)))
    ap1, ap2 = (1 + g) * a1, (1 + g) * a2
    cp1, cp2 = np.hypot(ap1, b1), np.hypot(ap2, b2)
    hp1 = np.where((ap1 == 0) & (b1 == 0), 0.0, np.degrees(np.arctan2(b1, ap1)) % 360)
    hp2 = np.where((ap2 == 0) & (b2 == 0), 0.0, np.degrees(np.arctan2(b2, ap2)) % 360)

    dl = L2 - L1
    dc = cp2 - cp1
    product = cp1 * cp2
    diff = hp2 - hp1
    dh = np.where(diff > 180, diff - 360, np.where(diff < -180, diff + 360, diff))
    dh = np.where(product == 0, 0.0, dh)
    dH = 2 * np.sqrt(product) * np.sin(np.radians(dh) / 2)

    lbar = (L1 + L2) / 2
    cpbar = (cp1 + cp2) / 2
    total = hp1 + hp2
    hbar = np.where(
        np.abs(hp1 - hp2) <= 180, total / 2,
        np.where(total < 360, (total + 360) / 2, (total - 360) / 2),
    )
    hbar = np.where(product == 0, total, hbar)

    t = (1 - 0.17 * np.cos(np.radians(hbar - 30)) + 0.24 * np.cos(np.radians(2 * hbar))
         + 0.32 * np.cos(np.radians(3 * hbar + 6)) - 0.20 * np.cos(np.radians(4 * hbar - 63)))
    dtheta = 30 * np.exp(-(((hbar - 275) / 25) ** 2))
    cp7 = cpbar ** 7
    rc = 2 * np.sqrt(cp7 / (cp7 + 25.0 ** 7))
    sl = 1 + 0.015 * (lbar - 50) ** 2 / np.sqrt(20 + (lbar - 50) ** 2)
    sc = 1 + 0.045 * cpbar
    sh = 1 + 0.015 * cpbar * t
    rt = -np.sin(np.radians(2 * dtheta)) * rc
    x, y, z = dl / (kl * sl), dc / (kc * sc), dH / (kh * sh)
    return np.sqrt(x * x + y * y + z * z + rt * y * z)


def delta_e_hex(a: str, b: str) -> float:
    return float(ciede2000(rgb8_to_lab(parse_hex(a)), rgb8_to_lab(parse_hex(b))))


def relative_luminance(rgb) -> float:
    """WCAG 2.2 relative luminance of encoded sRGB in 0..1."""
    lin = srgb_to_linear(rgb)
    return float(0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2])


def contrast_ratio(a, b) -> float:
    """WCAG contrast ratio, 1 to 21, of two encoded sRGB colours in 0..1."""
    la, lb = relative_luminance(np.asarray(a)), relative_luminance(np.asarray(b))
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


# --- Diagnosis of systematic colour errors ----------------------------------

def _ycbcr_round(rgb, enc: str, dec: str):
    """Encode R'G'B' to Y'CbCr with one matrix and decode with another."""
    coefficients = {"bt601": (0.299, 0.114), "bt709": (0.2126, 0.0722)}
    kr, kb = coefficients[enc]
    r, g, b = rgb
    y = kr * r + (1 - kr - kb) * g + kb * b
    cb, cr = (b - y) / (2 * (1 - kb)), (r - y) / (2 * (1 - kr))
    kr, kb = coefficients[dec]
    r2 = y + 2 * (1 - kr) * cr
    b2 = y + 2 * (1 - kb) * cb
    g2 = (y - kr * r2 - kb * b2) / (1 - kr - kb)
    return np.clip([r2, g2, b2], 0, 1)


def hypotheses(rgb):
    """(name, predicted colour, fix) for common pipeline faults applied to rgb (0..1)."""
    rgb = np.asarray(rgb, dtype=np.float64)
    p3_from_srgb = linear_to_srgb(np.linalg.solve(P3_TO_XYZ, SRGB_TO_XYZ @ srgb_to_linear(rgb)))
    srgb_from_p3 = linear_to_srgb(XYZ_TO_SRGB @ (P3_TO_XYZ @ srgb_to_linear(rgb)))
    return [
        ("BT.709 video decoded with the BT.601 matrix", _ycbcr_round(rgb, "bt709", "bt601"),
         "tag the file bt709 and decode with scale=in_color_matrix=bt709"),
        ("BT.601 data decoded with the BT.709 matrix", _ycbcr_round(rgb, "bt601", "bt709"),
         "convert with scale=out_color_matrix=bt709 before tagging bt709"),
        ("limited-range data shown as full range", (16 + rgb * 219) / 255,
         "set in_range/out_range explicitly and check color_range tags"),
        ("full-range data expanded as limited range", np.clip((rgb * 255 - 16) / 219, 0, 1),
         "the source is already full range; do not expand it again"),
        ("linear values written without the sRGB curve", srgb_to_linear(rgb),
         "apply the sRGB transfer on output (Blender: save through the view transform, not raw)"),
        ("sRGB curve applied twice", linear_to_srgb(rgb),
         "convert hex to linear before feeding a linear-light input (Blender colour sockets)"),
        ("Display P3 values read as sRGB", np.clip(p3_from_srgb, 0, 1),
         "convert to sRGB or keep the P3 profile through delivery"),
        ("sRGB values read as Display P3", np.clip(srgb_from_p3, 0, 1),
         "tag the source sRGB before compositing in a P3 project"),
    ]


def diagnose(expected: str, observed: str, limit: float = 1.5) -> dict:
    """Which pipeline fault, if any, turns the expected colour into the observed one."""
    want = np.array(parse_hex(expected)) / 255
    got = np.array(parse_hex(observed)) / 255
    base = float(ciede2000(srgb_to_lab(want), srgb_to_lab(got)))
    matches = []
    for name, predicted, fix in hypotheses(want):
        miss = float(ciede2000(srgb_to_lab(predicted), srgb_to_lab(got)))
        # A hypothesis must both land close and explain most of the error.
        if miss <= limit and miss < base * 0.5:
            matches.append({"cause": name, "predicted": to_hex(predicted), "residual": round(miss, 2), "fix": fix})
    matches.sort(key=lambda m: m["residual"])
    return {"expected": to_hex(want), "observed": to_hex(got), "delta_e": round(base, 2), "matches": matches}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Brand colour maths: Lab, CIEDE2000, WCAG contrast, fault diagnosis.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("lab", help="CIELAB (D65) of a hex colour")
    p.add_argument("colour")
    for name, text in (("delta", "CIEDE2000 between two hex colours"), ("contrast", "WCAG contrast ratio")):
        p = sub.add_parser(name, help=text)
        p.add_argument("a")
        p.add_argument("b")
    p = sub.add_parser("diagnose", help="name the pipeline fault behind a colour shift")
    p.add_argument("--expected", required=True, help="brand hex")
    p.add_argument("--observed", required=True, help="hex sampled from a flat area of the output")
    args = parser.parse_args(argv)
    try:
        if args.command == "lab":
            print(" ".join(f"{v:.4f}" for v in rgb8_to_lab(parse_hex(args.colour))))
        elif args.command == "delta":
            print(f"{delta_e_hex(args.a, args.b):.4f}")
        elif args.command == "contrast":
            a, b = (np.array(parse_hex(c)) / 255 for c in (args.a, args.b))
            print(f"{math.floor(contrast_ratio(a, b) * 100) / 100:.2f}")
        else:
            print(json.dumps(diagnose(args.expected, args.observed), indent=2))
    except ValueError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
