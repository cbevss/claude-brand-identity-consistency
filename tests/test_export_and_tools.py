import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pytest

import export_tokens
import frames
import palette_check
from conftest import ROOT

SCRIPTS = sorted(p for p in (ROOT / "scripts").glob("*.py") if p.name != "validate.py")
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_help(script):
    done = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "usage" in done.stdout


def test_css(brand):
    css = export_tokens.to_css(brand)
    for line in ("--color-tide: #1f6f8b;", "--color-accent: var(--color-ember);", "--font-weight-strong: 700;",
                 "--motion-duration-base: 400ms;", "--motion-ease-enter: cubic-bezier(0.16, 1, 0.3, 1);",
                 "--type-super-font-size: 54px;"):
        assert line in css


def test_blender_values_are_linear(brand):
    data = json.loads(export_tokens.to_blender(brand))
    ink = data["colours"]["color.ink"]["linear"]
    assert ink[0] == pytest.approx(((0x14 / 255 + 0.055) / 1.055) ** 2.4, abs=1e-6)


def test_committed_remotion_theme_is_current(brand):
    committed = (ROOT / "examples" / "advanced" / "remotion" / "src" / "theme.ts").read_text(encoding="utf-8")
    assert committed.replace("\r\n", "\n") == export_tokens.to_remotion(brand)


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="FFmpeg not on PATH")
def test_ffmpeg_matrix_fault_is_detected(brand, tmp_path):
    from PIL import Image
    Image.new("RGB", (1280, 720), (0x1F, 0x6F, 0x8B)).save(tmp_path / "tide.png")
    palette = palette_check.Palette(brand)
    drift = {}
    for name, matrix in (("right", "bt709"), ("wrong", "bt601")):
        mp4 = tmp_path / f"{name}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp_path / "tide.png"), "-vf",
                        f"scale=out_color_matrix={matrix}:out_range=limited,format=yuv420p,"
                        "setparams=color_primaries=bt709:color_trc=bt709",
                        "-c:v", "libx264", "-crf", "1", str(mp4)], check=True)
        assert frames.probe(mp4)["pix_fmt"] == "yuv420p"
        files, _ = frames.extract(mp4, tmp_path / name, matrix="bt709")
        result = palette_check.evaluate(frames.load_rgb(files[0]), palette)
        drift[name] = result["colours"]["color.tide"]["drift"]
    assert drift["right"] < 1.0 and drift["wrong"] > 3.0


def test_untagged_video_assumption():
    assert frames.decode_settings({"height": 1080, "pix_fmt": "yuv420p"})[:2] == ("bt709", "limited")
    matrix, range_, notes = frames.decode_settings({"height": 480, "pix_fmt": "yuv420p"})
    assert matrix == "bt601" and notes
    assert frames.decode_settings({"pix_fmt": "rgb24"})[0] is None


@pytest.mark.skipif(BLENDER is None, reason="Blender not on PATH and BLENDER not set")
def test_blender_standard_view_keeps_brand_colours(brand, tmp_path):
    export_tokens.main([str(ROOT / "templates" / "brand.tokens.json"), "--out", str(tmp_path),
                        "--format", "blender"])
    subprocess.run([BLENDER, "-b", "-t", "4", "--python-exit-code", "1", "--python",
                    str(ROOT / "scripts" / "blender_brand.py"), "--", "--colours",
                    str(tmp_path / "brand_colours.json"), "--render", str(tmp_path / "card.png"),
                    "--width", "320", "--height", "180"], check=True, capture_output=True)
    pixel = frames.load_rgb(tmp_path / "card.png")[10, 10]
    assert np.abs(pixel.astype(int) - [0x14, 0x22, 0x2B]).max() <= 1
