"""Inputs that would make a checker report a false pass, or damage a user's files."""
import copy
import json
import shutil
import struct
import subprocess

import numpy as np
import pytest
from PIL import Image, ImageCms

import campaign_report
import colour
import frames
import logo_check
import palette_check
import tokens
from conftest import ROOT

TEMPLATE = json.loads((ROOT / "templates" / "brand.tokens.json").read_text(encoding="utf-8"))
needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="FFmpeg not on PATH")


def edited(change):
    document = copy.deepcopy(TEMPLATE)
    change(document["$extensions"][tokens.EXTENSION])
    return document


BROKEN = {
    "unknown section": lambda r: r.update(contrastPair=r.pop("contrastPairs")),
    "unknown field": lambda r: r["logo"].update(safeMargn=0.2),
    "wrong type": lambda r: r.update(motion=[]),
    "out of range": lambda r: r["palette"].update(maxOffShare=3),
    "bad enum": lambda r: r["logo"].update(positions=["middle"]),
    "three-colour mix": lambda r: r["palette"]["mixes"].append(["{color.ink}"] * 3),
    "zero tolerance": lambda r: r["palette"].update(tolerance=0),
    "empty palette": lambda r: r["palette"].update(colours=[]),
    "no minimum height": lambda r: r["logo"].update(minHeight={}),
    "missing aspect": lambda r: r["logo"].pop("aspectRatio"),
    "not a reference": lambda r: r["logo"].update(colours=["color.ink"]),
}


@pytest.mark.parametrize("name", BROKEN)
def test_rule_mistakes_are_errors_and_agree_with_jsonschema(name):
    jsonschema = pytest.importorskip("jsonschema")
    document = edited(BROKEN[name])
    schema = json.loads((ROOT / "templates" / "brand-rules.schema.json").read_text(encoding="utf-8"))
    assert tokens.Tokens(document).errors
    assert not jsonschema.Draft202012Validator(schema).is_valid(document["$extensions"][tokens.EXTENSION])


def test_limit_on_a_colour_outside_the_palette_is_an_error():
    document = edited(lambda r: r["palette"].update(maxShare={"{color.embr}": 0.1}))
    assert any("maxShare" in e for e in tokens.Tokens(document).errors)


def test_out_of_gamut_token_warns():
    vivid = {"$type": "color", "$value": {"colorSpace": "display-p3", "components": [0, 1, 0]}}
    assert any("gamut" in w for w in tokens.Tokens({"a": vivid}).warnings)


def test_pointer_into_an_inherited_token():
    t = tokens.Tokens({"base": {"$type": "number", "n": {"$value": 1},
                                "c": {"$type": "color", "$value": {"colorSpace": "srgb", "components": [0.25, 0, 0]}}},
                       "child": {"$extends": "{base}"},
                       "red": {"$type": "number", "$ref": "#/child/c/$value/components/0"}})
    assert not t.errors and t.values["red"] == ("number", 0.25)


def test_matte_with_opaque_alpha_uses_luminance(tmp_path):
    matte = Image.new("RGBA", (400, 200), (0, 0, 0, 255))
    matte.paste((255, 255, 255, 255), (100, 80, 200, 105))
    matte.save(tmp_path / "m.png")
    assert logo_check.bbox(frames.load_matte(tmp_path / "m.png") > 0.5) == (100, 80, 100, 25)


def display_p3_profile() -> bytes:
    """A minimal ICC v4 Display P3 matrix profile (D50-adapted primaries, sRGB curve)."""
    s15 = lambda *v: b"".join(struct.pack(">i", round(x * 65536)) for x in v)  # noqa: E731
    text = "Display P3".encode("utf-16-be")
    name = b"mluc" + bytes(4) + struct.pack(">II", 1, 12) + b"enUS" + struct.pack(">II", len(text), 28) + text
    curve = b"para" + bytes(4) + struct.pack(">HH", 3, 0) + s15(2.4, 1 / 1.055, 0.055 / 1.055, 1 / 12.92, 0.04045)
    xyz = lambda *v: b"XYZ " + bytes(4) + s15(*v)  # noqa: E731
    tags = {b"desc": name, b"cprt": name, b"wtpt": xyz(0.9642, 1, 0.8249), b"rXYZ": xyz(0.51512, 0.2412, -0.00105),
            b"gXYZ": xyz(0.29198, 0.69225, 0.04189), b"bXYZ": xyz(0.1571, 0.06657, 0.78407),
            b"rTRC": curve, b"gTRC": curve, b"bTRC": curve}
    table, body, offset = b"", b"", 128 + 4 + 12 * len(tags)
    for key, data in tags.items():
        data += bytes(-len(data) % 4)
        table += key + struct.pack(">II", offset + len(body), len(data))
        body += data
    size = offset + len(body)
    header = (struct.pack(">I", size) + bytes(4) + bytes([4, 0x30, 0, 0]) + b"mntrRGB XYZ "
              + struct.pack(">6H", 2026, 1, 1, 0, 0, 0) + b"acsp" + bytes(28) + s15(0.9642, 1, 0.8249))
    return header + bytes(128 - len(header)) + struct.pack(">I", len(tags)) + table + body


def test_embedded_profile_is_applied(tmp_path):
    """A Display P3 screenshot of a brand colour is judged by its colour, not its raw code values."""
    tide = np.array([0x1F, 0x6F, 0x8B])
    linear = np.linalg.solve(colour.P3_TO_XYZ, colour.SRGB_TO_XYZ @ colour.srgb_to_linear(tide / 255))
    raw = np.round(colour.linear_to_srgb(linear) * 255).astype(int)
    assert np.abs(raw - tide).max() > 10
    Image.new("RGB", (8, 8), tuple(int(v) for v in raw)).save(tmp_path / "p3.png", icc_profile=display_p3_profile())
    assert np.abs(frames.load_rgb(tmp_path / "p3.png")[0, 0].astype(int) - tide).max() <= 1
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.new("RGB", (8, 8), tuple(int(v) for v in tide)).save(tmp_path / "srgb.png", icc_profile=srgb)
    assert (frames.load_rgb(tmp_path / "srgb.png")[0, 0] == tide).all()


def test_hdr_is_refused_and_wide_primaries_are_noted():
    with pytest.raises(ValueError, match="HDR"):
        frames.decode_settings({"height": 2160, "pix_fmt": "yuv420p10le", "color_transfer": "smpte2084"})
    notes = frames.decode_settings({"height": 2160, "pix_fmt": "yuv420p", "color_space": "bt709",
                                    "color_primaries": "smpte432"})[2]
    assert any("not converted" in n for n in notes)


def test_wrong_colour_outside_warn_is_diagnosed(brand):
    frame = np.tile(np.array([0x14, 0x22, 0x2B], dtype=np.uint8), (100, 100, 1))
    frame[:20, :20] = (0xD6, 0x49, 0x4E)          # ember after a 709-as-601 decode, dE00 5.6
    result = palette_check.evaluate(frame, palette_check.Palette(brand), scope="all")
    assert any("wrong color.ember" in f and "BT.601 matrix" in f for f in result["failures"])


def test_mask_size_mismatch_is_explained(brand):
    with pytest.raises(ValueError, match="mask is 5x5"):
        palette_check.evaluate(np.zeros((10, 10, 3), np.uint8), palette_check.Palette(brand), mask=np.ones((5, 5)))


@needs_ffmpeg
def test_extract_times_and_leaves_other_files_alone(tmp_path):
    # Frame n is a flat grey of 16 + 2n, so a decoded sample says which frame it was.
    video = tmp_path / "cut [50%].mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=black:s=64x64:r=30:d=3,format=yuv420p,geq=lum='16+2*N':cb=128:cr=128",
                    "-c:v", "libx264", "-crf", "1", str(video)], check=True)
    out = tmp_path / "frames"
    out.mkdir()
    (out / "cut [50%]_final_0001.png").write_bytes(b"keep")
    files, _ = frames.extract(video, out, 0.5, "bt601")
    index = [round(float(frames.load_rgb(f)[30, 30, 0]) * 219 / 255 / 2) for f in files]
    assert index == [0, 15, 30, 45, 60, 75]
    assert (out / "cut [50%]_final_0001.png").read_bytes() == b"keep"
    rgb, _ = frames.grab(video, 1.5, "bt601")
    assert round(float(rgb[30, 30, 0]) * 219 / 255 / 2) == 45
    with pytest.raises(ValueError, match="no frame"):
        frames.grab(video, 9)


@needs_ffmpeg
def test_campaign_reads_the_delivered_video(brand, tmp_path):
    import make_assets
    (tmp_path / "brand.tokens.json").write_text(json.dumps(TEMPLATE), encoding="utf-8")
    frame, matte, others = make_assets.layout(brand, 1280, 720)
    frame.save(tmp_path / "end.png")
    matte.save(tmp_path / "logo.png")
    others.save(tmp_path / "others.png")
    results = {}
    for matrix in ("bt709", "bt601"):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "30", "-t", "1", "-i",
                        str(tmp_path / "end.png"), "-vf",
                        f"scale=out_color_matrix={matrix}:out_range=limited,format=yuv420p,"
                        "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
                        "-c:v", "libx264", "-crf", "12", str(tmp_path / f"{matrix}.mp4")], check=True)
        manifest = {"tokens": "brand.tokens.json", "deliverables": [
            {"id": "16x9", "width": 1280, "height": 720, "fps": 30, "endCardSeconds": 2, "frames": [
                {"file": f"{matrix}.mp4", "time": 0.5, "role": "endcard", "logo": {"matte": "logo.png"},
                 "others": "others.png"}]}]}
        (tmp_path / "m.json").write_text(json.dumps(manifest), encoding="utf-8")
        results[matrix] = campaign_report.build(tmp_path / "m.json")[0]
    assert results["bt709"]["pass"], results["bt709"]["deliverables"][0]["failures"]
    assert any("color.tide" in f for f in results["bt601"]["deliverables"][0]["failures"])


@needs_ffmpeg
def test_correct_super_over_footage_passes_with_flat_scope_and_mask(brand, tmp_path):
    from PIL import ImageDraw, ImageFont
    noise = np.random.default_rng(3).integers(0, 255, (45, 80, 3), np.uint8)
    frame = Image.fromarray(noise).resize((1280, 720), Image.BICUBIC)
    mask = Image.new("L", frame.size)
    ImageDraw.Draw(mask).rectangle([200, 480, 1080, 620], fill=255)
    draw = ImageDraw.Draw(frame)
    draw.rectangle([200, 480, 1080, 620], fill="#1f6f8b")
    draw.text((640, 550), "Light that waits up", font=ImageFont.load_default(80), fill="#f4efe6", anchor="mm")
    frame.save(tmp_path / "super.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp_path / "super.png"), "-vf",
                    "scale=out_color_matrix=bt709:out_range=limited,format=yuv420p,"
                    "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
                    "-c:v", "libx264", "-crf", "16", str(tmp_path / "super.mp4")], check=True)
    rgb, notes = frames.grab(tmp_path / "super.mp4", 0)
    palette = palette_check.Palette(brand)
    result = palette_check.evaluate(rgb, palette, "flat", np.asarray(mask) / 255)
    assert result["pass"] and not notes, result["failures"]
