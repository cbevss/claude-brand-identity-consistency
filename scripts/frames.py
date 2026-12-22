#!/usr/bin/env python3
"""Load frames as 8-bit sRGB, from image files or from video through FFmpeg.

The YUV to RGB matrix decides whether brand colours survive decoding, so it is
always passed explicitly. An untagged file is assumed to be BT.709 when it is
720 lines or taller and BT.601 below that, and the assumption is reported.

HDR (PQ or HLG) input is refused: its code values cannot be compared with sRGB.
Still images with an embedded ICC profile other than sRGB (screenshots from wide
gamut displays, for example) are converted to sRGB before they are judged.

Command line:
    frames.py extract spot.mp4 --out frames --every 0.5
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".mxf", ".avi"}


def pillow():
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit("error: Pillow is required: python -m pip install pillow numpy")
    return Image


def _to_srgb_profile(image):
    """Convert through the embedded ICC profile, unless it is absent or already sRGB."""
    data = image.info.get("icc_profile")
    if not data or image.mode in ("I", "F") or image.mode.startswith("I;16"):
        return image
    from PIL import ImageCms
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(data))
        if "srgb" in ImageCms.getProfileDescription(source).lower():
            return image
        alpha = image.convert("RGBA").getchannel("A") if image.mode in ("RGBA", "LA", "P") else None
        flat = image if image.mode in ("RGB", "CMYK", "L") else image.convert("L" if image.mode == "LA" else "RGB")
        out = ImageCms.profileToProfile(flat, source, ImageCms.createProfile("sRGB"),
                                        renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC, outputMode="RGB")
    except ImageCms.PyCMSError as problem:
        raise ValueError(f"cannot apply the embedded ICC profile: {problem}") from None
    if alpha is not None:
        out.putalpha(alpha)
    return out


def load_rgb(path) -> np.ndarray:
    """(height, width, 3) uint8 sRGB. Transparency is composited over black."""
    Image = pillow()
    with Image.open(path) as image:
        image = _to_srgb_profile(image)
        if image.mode in ("RGBA", "LA") or "transparency" in image.info:
            rgba = image.convert("RGBA")
            base = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
            return np.asarray(Image.alpha_composite(base, rgba).convert("RGB"))
        return np.asarray(image.convert("RGB"))


def load_matte(path) -> np.ndarray:
    """Coverage in 0..1: the alpha channel if it carries a shape, otherwise luminance."""
    Image = pillow()
    with Image.open(path) as image:
        if "transparency" in image.info:
            image = image.convert("RGBA")
        # White-on-black mattes are often saved as RGBA with a fully opaque alpha.
        if "A" in image.getbands() and image.getchannel("A").getextrema()[0] < 255:
            return np.asarray(image.getchannel("A"), dtype=np.float32) / 255
        return np.asarray(image.convert("L"), dtype=np.float32) / 255


def find_tool(name: str) -> str:
    found = os.environ.get(name.upper()) or shutil.which(name)
    if not found:
        raise SystemExit(f"error: {name} not found; add it to PATH or set the {name.upper()} variable")
    return found


def probe(video) -> dict:
    done = subprocess.run(
        [find_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,color_space,color_transfer,color_primaries,color_range,pix_fmt,r_frame_rate", "-of", "json", str(video)],
        capture_output=True, text=True)
    if done.returncode or not json.loads(done.stdout or "{}").get("streams"):
        raise SystemExit(f"error: cannot read video {video}: {done.stderr.strip()}")
    return json.loads(done.stdout)["streams"][0]


def decode_settings(info: dict, matrix: str | None = None) -> tuple[str | None, str, list[str]]:
    """(matrix, range, notes) to decode with. matrix is None for RGB sources."""
    notes: list[str] = []
    if info.get("color_transfer") in ("smpte2084", "arib-std-b67"):
        raise ValueError(f"the video is HDR ({info['color_transfer']}); check its SDR BT.709 version instead")
    if info.get("color_primaries") in ("bt2020", "smpte431", "smpte432"):
        notes.append(f"primaries are {info['color_primaries']} and are not converted: "
                     "colour results are unreliable, check a BT.709 version")
    pix = info.get("pix_fmt", "")
    if pix.startswith(("rgb", "bgr", "gbr", "pal8", "argb", "rgba", "bgra")):
        return None, "full", notes
    if matrix is None:
        tagged = info.get("color_space")
        names = {"bt709": "bt709", "smpte170m": "bt601", "bt470bg": "bt601", "smpte240m": "smpte240m",
                 "bt2020nc": "bt2020"}
        if tagged in names:
            matrix = names[tagged]
        else:
            matrix = "bt709" if info.get("height", 0) >= 720 else "bt601"
            known = tagged and tagged != "unknown"
            notes.append(f"colour matrix {'tag ' + tagged + ' is not supported' if known else 'is not tagged'}; "
                         f"assumed {matrix}")
    full = info.get("color_range") == "pc" or pix.startswith("yuvj")
    return matrix, "full" if full else "limited", notes


def extract(video, out_dir, every: float = 1.0, matrix: str | None = None) -> tuple[list[Path], list[str]]:
    """Write one PNG every `every` seconds; file n (from 1) is the frame at (n - 1) * every."""
    if every <= 0:
        raise ValueError("every must be greater than zero")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    matrix, range_, notes = decode_settings(probe(video), matrix)
    chain = [f"fps=1/{every}:round=up"]
    if matrix:
        chain.append(f"scale=in_color_matrix={matrix}:in_range={range_}:out_range=full:"
                     "flags=accurate_rnd+full_chroma_int+bitexact")
    chain.append("format=rgb24")
    stem = Path(video).stem
    ours = re.compile(re.escape(stem) + r"_\d{4,}\.png")
    for old in [p for p in out.iterdir() if ours.fullmatch(p.name)]:
        old.unlink()
    pattern = str(out / f"{stem}_").replace("%", "%%") + "%04d.png"
    done = subprocess.run(
        [find_tool("ffmpeg"), "-v", "error", "-y", "-i", str(video), "-vf", ",".join(chain),
         pattern], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"error: ffmpeg failed: {done.stderr.strip()}")
    files = sorted(p for p in out.iterdir() if ours.fullmatch(p.name))
    if not files:
        raise SystemExit(f"error: no frames extracted from {video}")
    return files, notes


def grab(video, seconds: float, matrix: str | None = None) -> tuple[np.ndarray, list[str]]:
    """The frame shown at `seconds`, as load_rgb would return it, plus decode notes."""
    matrix, range_, notes = decode_settings(probe(video), matrix)
    chain = (f"scale=in_color_matrix={matrix}:in_range={range_}:out_range=full:"
             "flags=accurate_rnd+full_chroma_int+bitexact,") if matrix else ""
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch) / "frame.png"
        done = subprocess.run(
            [find_tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{seconds:.6f}", "-i", str(video),
             "-vf", chain + "format=rgb24", "-frames:v", "1", str(target)], capture_output=True, text=True)
        if done.returncode or not target.exists():
            raise ValueError(f"no frame at {seconds} s in {video} {done.stderr.strip()}".strip())
        return load_rgb(target), notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract sRGB frames from video with an explicit colour matrix.")
    parser.add_argument("command", choices=["extract"])
    parser.add_argument("video")
    parser.add_argument("--out", required=True)
    parser.add_argument("--every", type=float, default=1.0, help="seconds between frames")
    parser.add_argument("--matrix", choices=["bt601", "bt709", "bt2020"], help="override the file's tag")
    args = parser.parse_args(argv)
    try:
        files, notes = extract(args.video, args.out, args.every, args.matrix)
    except ValueError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    for note in notes:
        print("note:", note)
    print(f"{len(files)} frame(s) written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
