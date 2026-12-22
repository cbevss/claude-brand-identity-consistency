import numpy as np
import pytest

import colour
from conftest import ROOT


def sharma():
    return np.loadtxt(ROOT / "tests" / "data" / "sharma2005.tsv")


def test_all_published_ciede2000_pairs():
    rows = sharma()
    assert rows.shape == (34, 7)
    got = colour.ciede2000(rows[:, 0:3], rows[:, 3:6])
    assert np.abs(got - rows[:, 6]).max() < 1e-4


def test_ciede2000_is_symmetric_and_zero_on_identity():
    rows = sharma()
    assert np.allclose(colour.ciede2000(rows[:, 0:3], rows[:, 3:6]), colour.ciede2000(rows[:, 3:6], rows[:, 0:3]))
    assert np.all(colour.ciede2000(rows[:, 0:3], rows[:, 0:3]) == 0)


def test_lab_anchors():
    assert np.allclose(colour.rgb8_to_lab([255, 255, 255]), [100, 0, 0], atol=1e-3)
    assert np.allclose(colour.rgb8_to_lab([0, 0, 0]), [0, 0, 0], atol=1e-9)
    # sRGB red referred to D65.
    assert np.allclose(colour.rgb8_to_lab([255, 0, 0]), [53.24, 80.09, 67.20], atol=0.02)


def test_wcag_contrast_anchors():
    assert colour.contrast_ratio([1, 1, 1], [0, 0, 0]) == pytest.approx(21)
    grey = np.array([0x76] * 3) / 255
    assert colour.contrast_ratio(grey, [1, 1, 1]) == pytest.approx(4.54, abs=0.01)


def test_diagnose_names_the_matrix_fault():
    wrong = colour.to_hex(colour.hypotheses(np.array(colour.parse_hex("#1f6f8b")) / 255)[0][1])
    result = colour.diagnose("#1f6f8b", wrong)
    assert result["matches"][0]["cause"] == "BT.709 video decoded with the BT.601 matrix"
    assert colour.diagnose("#1f6f8b", "#1f6f8b")["matches"] == []


def test_grey_is_immune_to_matrix_faults():
    for _, predicted, _ in colour.hypotheses(np.array([0.5, 0.5, 0.5]))[:2]:
        assert np.allclose(predicted, 0.5)


def test_bad_hex_is_rejected():
    with pytest.raises(ValueError):
        colour.parse_hex("#12345")
    assert colour.main(["delta", "#123", "nothex"]) == 2
