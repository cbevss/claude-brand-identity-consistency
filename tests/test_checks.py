import json
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image

import campaign_report
import logo_check
import make_assets
import motion_tone_check
import palette_check
from conftest import ROOT


def rgb8(brand, name):
    return np.array(make_assets.rgb8(brand, name), dtype=np.uint8)


def card(brand, **options):
    options.setdefault("width", 960)
    options.setdefault("height", 540)
    width, height = options.pop("width"), options.pop("height")
    return [np.asarray(x) for x in make_assets.layout(brand, width, height, **options)]


def test_known_shares(brand):
    frame = np.tile(rgb8(brand, "color.ink"), (100, 200, 1))
    frame[:, 150:] = (0, 255, 0)
    result = palette_check.evaluate(frame, palette_check.Palette(brand), scope="all")
    assert result["shares"] == {"on": 0.75, "near": 0.0, "blend": 0.0, "off": 0.25}
    assert result["off_clusters"][0]["colour"] == "#00ff00" and not result["pass"]


def test_flat_scope_drops_edges(brand):
    frame = np.tile(rgb8(brand, "color.ink"), (50, 50, 1))
    frame[:, 25:] = rgb8(brand, "color.paper")
    mask = palette_check.flat_mask(frame, radius=2)
    assert not mask[:, 23:27].any() and mask[:, :23].all() and mask[:, 27:].all()


def test_declared_mix_is_a_blend_not_a_fault(brand):
    a, b = rgb8(brand, "color.ink").astype(float), rgb8(brand, "color.paper").astype(float)
    frame = np.tile(np.round(a + (b - a) * 0.5).astype(np.uint8), (20, 20, 1))
    result = palette_check.evaluate(frame, palette_check.Palette(brand), scope="all")
    assert result["shares"]["blend"] == 1.0 and result["pass"]


def test_small_wrong_accent_still_fails(brand):
    frame = np.tile(rgb8(brand, "color.ink"), (200, 200, 1))
    frame[:10, :10] = (0xD6, 0x49, 0x4E)          # 0.25 percent of the frame
    result = palette_check.evaluate(frame, palette_check.Palette(brand), scope="all")
    assert any("wrong color.ember" in f for f in result["failures"])


def test_accent_share_limit(brand):
    frame = np.tile(rgb8(brand, "color.ink"), (10, 10, 1))
    frame[:3] = rgb8(brand, "color.ember")
    result = palette_check.evaluate(frame, palette_check.Palette(brand), scope="all")
    assert any("above its 15% limit" in f for f in result["failures"])


def test_logo_master_has_the_declared_proportion():
    mark = make_assets.logo(200, (255, 255, 255))
    assert logo_check.bbox(np.asarray(mark)[..., 3] > 127) == (0, 0, 800, 200)


def test_clean_card_passes_by_matte_box_and_template(brand):
    frame, matte, others = card(brand)
    coverage = matte / 255
    exact = logo_check.check(frame, brand, coverage=coverage, others=others / 255)
    assert exact["pass"], exact["checks"]
    by_box = logo_check.check(frame, brand, box=exact["box"])
    assert by_box["pass"], by_box["checks"]
    master = np.asarray(make_assets.logo(300, (255, 255, 255)))[..., 3] / 255
    found = logo_check.locate(frame, master, min_height=24)
    assert found["score"] > 0.95
    assert np.abs(np.array(found["box"]) - exact["box"]).max() <= 2


def failed(result):
    return {c["check"] for c in result["checks"] if not c["pass"]}


def test_small_logo(brand):
    frame, matte, _ = card(brand, logo_fraction=0.05)
    assert "minimum height (px)" in failed(logo_check.check(frame, brand, coverage=matte / 255))


def test_intruder_with_and_without_layer_matte(brand):
    frame, matte, others = card(brand, intruder="Free delivery this week")
    exact = logo_check.check(frame, brand, coverage=matte / 255, others=others / 255)
    assert "other layers in clear space (px)" in failed(exact)
    estimated = logo_check.check(frame, brand, coverage=matte / 255)
    assert "clear zone disturbed (fraction, estimated)" in failed(estimated)


def test_stretched_recoloured_and_badly_placed_logo(brand):
    frame = np.tile(rgb8(brand, "color.ink"), (540, 960, 1))
    mark = make_assets.logo(60, (0x1F, 0x6F, 0x8B)).resize((276, 60))
    image = Image.fromarray(frame)
    image.paste(mark, (10, 10), mark)
    matte = Image.new("L", image.size)
    matte.paste(mark.getchannel("A"), (10, 10))
    result = logo_check.check(np.asarray(image), brand, coverage=np.asarray(matte) / 255)
    assert failed(result) >= {"proportion error", "logo colour (dE00)", "contrast (5th percentile)",
                              "safe margin (fraction)", "clear space to frame edge (px)"}


def test_motion_and_voice(brand):
    good = json.loads((ROOT / "templates" / "motion-and-copy.json").read_text(encoding="utf-8"))
    assert motion_tone_check.check_motion(good["motion"], good["fps"], brand) == []
    assert motion_tone_check.check_voice(good["supers"], brand) == []
    bad = motion_tone_check.check_motion([{"name": "x", "kind": "exit", "ms": 400, "easing": "motion.ease.enter"}],
                                         30, brand)
    assert bad == ["x: exit animation uses the motion.ease.enter curve"]
    problems = motion_tone_check.check_voice(["GUARANTEED nimbrel glow!"], brand)
    assert len(problems) == 3


@pytest.fixture(scope="module", params=[False, True], ids=["faulty", "fixed"])
def campaign(request, tmp_path_factory):
    out = tmp_path_factory.mktemp("campaign")
    command = [sys.executable, str(ROOT / "examples" / "intermediate" / "make_campaign.py"), "--out", str(out)]
    subprocess.run(command + (["--fixed"] if request.param else []), check=True, capture_output=True)
    return request.param, out


def test_campaign_report(campaign):
    fixed, out = campaign
    code = campaign_report.main([str(out / "campaign.manifest.json"), "--out", str(out / "report")])
    report = json.loads((out / "report" / "report.json").read_text(encoding="utf-8"))
    assert (out / "report" / "sheet.png").stat().st_size > 0
    by_id = {d["id"]: d["failures"] for d in report["deliverables"]}
    spread = report["across"][0]
    if fixed:
        assert code == 0 and report["pass"] and not any(by_id.values())
        return
    assert code == 1
    assert by_id["16x9"] == [] and by_id["9x16"] == []
    assert len(by_id["1x1"]) == 1 and "other layers in clear space" in by_id["1x1"][0]
    text = "\n".join(by_id["4x5"])
    for expected in ("looks like a wrong color.tide", "567 ms", "linear", "guaranteed", "write 'Nimbrel'"):
        assert expected in text
    assert not spread["pass"] and spread["value"] == pytest.approx(0.8, abs=0.02)


def test_campaign_manifest_errors(tmp_path):
    bad = tmp_path / "m.json"
    bad.write_text("{}", encoding="utf-8")
    assert campaign_report.main([str(bad), "--out", str(tmp_path / "r")]) == 2


def test_template_manifest_runs(brand, tmp_path):
    """The shipped manifest template is a working shape: build the files it names and run it."""
    template = json.loads((ROOT / "templates" / "campaign.manifest.json").read_text(encoding="utf-8"))
    (tmp_path / "brand.tokens.json").write_bytes((ROOT / "templates" / "brand.tokens.json").read_bytes())
    (tmp_path / "stills").mkdir()
    (tmp_path / "mattes").mkdir()
    make_assets.logo(400, (255, 255, 255)).save(tmp_path / "logo.png")
    for ratio, size in (("16x9", (1920, 1080)), ("9x16", (1080, 1920))):
        frame, matte, others = make_assets.layout(brand, *size)
        for name in (f"{ratio}_end", f"{ratio}_super"):
            frame.save(tmp_path / "stills" / f"{name}.png")
        matte.save(tmp_path / "mattes" / f"{ratio}_end_logo.png")
        others.save(tmp_path / "mattes" / f"{ratio}_end_others.png")
        others.save(tmp_path / "mattes" / f"{ratio}_super_graphics.png")
    (tmp_path / "m.json").write_text(json.dumps(template), encoding="utf-8")
    report, _ = campaign_report.build(tmp_path / "m.json")
    assert report["pass"], [d["failures"] for d in report["deliverables"]] + report["across"]
