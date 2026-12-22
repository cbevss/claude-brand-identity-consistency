import copy
import json

import numpy as np
import pytest

import tokens
from conftest import ROOT

TEMPLATE = json.loads((ROOT / "templates" / "brand.tokens.json").read_text(encoding="utf-8"))
RED = {"colorSpace": "srgb", "components": [1, 0, 0]}


def errors(document):
    return "\n".join(tokens.Tokens(document).errors)


def test_template_is_valid_and_aliases_resolve(brand):
    assert not brand.errors and not brand.warnings
    assert brand.lookup("{color.accent}") == brand.lookup("color.ember")
    assert brand.values["type.headline"][1]["fontFamily"][0] == "Georgia"


def test_type_comes_from_token_reference_then_group():
    t = tokens.Tokens({"c": {"$type": "color", "red": {"$value": RED}},
                       "n": {"$type": "number", "alias": {"$value": "{c.red}"}}})
    assert t.values["n.alias"][0] == "color"
    assert "no $type" in errors({"a": {"$value": 1}})


def test_group_extends_and_json_pointer():
    t = tokens.Tokens({
        "base": {"$type": "color", "a": {"$value": RED}, "b": {"$value": RED}},
        "child": {"$extends": "{base}", "b": {"$value": {"colorSpace": "srgb", "components": [0, 1, 0]}}},
        "green": {"$type": "number", "$ref": "#/child/b/$value/components/1"},
    })
    assert not [e for e in t.errors]
    assert t.values["child.a"][1] == RED
    assert t.values["child.b"][1]["components"] == [0, 1, 0]
    assert t.values["green"] == ("number", 1)


@pytest.mark.parametrize("document, message", [
    ({"a": {"$type": "number", "$value": "{b}"}, "b": {"$type": "number", "$value": "{a}"}}, "circular"),
    ({"a": {"$extends": "{b}"}, "b": {"$extends": "{a}"}}, "circular"),
    ({"a": {"$type": "number", "$value": "{nope}"}}, "missing token"),
    ({"a": {"$type": "color", "$value": "#ff0000"}}, "colorSpace"),
    ({"a": {"$type": "color", "$value": {"colorSpace": "srgb", "components": [255, 0, 0]}}}, "0 to 1"),
    ({"a": {"$type": "dimension", "$value": "4px"}}, "dimension"),
    ({"a": {"$type": "duration", "$value": {"value": 1, "unit": "min"}}}, "duration"),
    ({"a": {"$type": "cubicBezier", "$value": [1.5, 0, 0, 1]}}, "x values"),
    ({"a": {"$type": "fontWeight", "$value": "Bold"}}, "fontWeight"),
    ({"a.b": {"$type": "number", "$value": 1}}, "full stops"),
    ({"a": {"$type": "number", "$value": 1, "child": {"$value": 2}}}, "both token and group"),
])
def test_invalid_files(document, message):
    assert message in errors(document)


def test_brand_rules_catch_low_contrast_and_missing_references():
    document = copy.deepcopy(TEMPLATE)
    rules = document["$extensions"][tokens.EXTENSION]
    rules["contrastPairs"].append({"foreground": "{color.ember}", "background": "{color.sand}", "min": 4.5})
    rules["palette"]["colours"].append("{color.missing}")
    text = errors(document)
    assert "below 4.5:1" in text and "color.missing" in text


def test_stale_hex_fallback_is_a_warning():
    t = tokens.Tokens({"a": {"$type": "color", "$value": dict(RED, hex="#00ff00")}})
    assert any("hex fallback" in w for w in t.warnings)


@pytest.mark.parametrize("space, components", [
    ("oklab", [0.627955, 0.224863, 0.125846]), ("oklch", [0.627955, 0.257683, 29.2339]),
    ("lab", [54.29, 80.805, 69.891]), ("lch", [54.29, 106.837, 40.858]),
    ("srgb-linear", [1, 0, 0]), ("display-p3", [0.9175, 0.2003, 0.1386]),
    ("xyz-d65", [0.412391, 0.212639, 0.019331]), ("hsl", [0, 100, 50]), ("hwb", [0, 0, 0]),
])
def test_colour_spaces_reach_srgb_red(space, components):
    got = tokens.to_srgb({"colorSpace": space, "components": components})
    assert np.allclose(got, [1, 0, 0], atol=0.004)


def test_rules_block_matches_json_schema():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "templates" / "brand-rules.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(TEMPLATE["$extensions"][tokens.EXTENSION], schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"name": "x", "palette": {"colors": []}}, schema)
