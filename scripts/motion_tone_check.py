#!/usr/bin/env python3
"""Lint a motion list and on-screen copy against the brand's motion and voice rules.

Input JSON:
  {"fps": 30,
   "motion": [{"name": "headline in", "kind": "enter", "frames": 12,
               "easing": "motion.ease.enter"}],
   "supers": ["Light that keeps its promise"]}
Duration is `frames` (with fps) or `ms`. Easing is a token path, four Bezier
numbers, or "linear" or "spring".

    motion_tone_check.py cut.json --tokens brand.tokens.json

Exit code: 0 pass, 1 fail, 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import tokens as brand_tokens


def check_motion(items: list[dict], fps: float | None, tokens: brand_tokens.Tokens) -> list[str]:
    rules = tokens.rules.get("motion")
    if not rules:
        return [] if not items else ["the token file has no motion rules"]
    durations = {}
    for ref in rules.get("durations", []):
        value = tokens.lookup(ref, "duration")
        durations[ref.strip("{}")] = value["value"] * (1000 if value["unit"] == "s" else 1)
    easings = {ref.strip("{}"): tokens.lookup(ref, "cubicBezier") for ref in rules.get("easings", [])}
    tolerance = rules.get("durationToleranceMs", 34)
    problems = []
    for item in items:
        name = item.get("name", "unnamed")
        if "ms" in item:
            ms = item["ms"]
        elif "frames" in item and (fps or item.get("fps")):
            ms = item["frames"] * 1000 / (item.get("fps") or fps)
        else:
            raise ValueError(f"motion {name!r}: give ms, or frames with fps")
        if durations and not any(abs(ms - d) <= tolerance for d in durations.values()):
            allowed = ", ".join(f"{d:g}" for d in sorted(durations.values()))
            problems.append(f"{name}: {ms:.0f} ms is not a brand duration ({allowed} ms)")
        easing = item.get("easing", "linear")
        if isinstance(easing, str) and easing.strip("{}") in easings:
            used = easing.strip("{}")
        elif isinstance(easing, list) and len(easing) == 4:
            used = next((k for k, v in easings.items() if all(abs(a - b) <= 0.01 for a, b in zip(v, easing))), None)
        else:
            used = None
        if used is None:
            problems.append(f"{name}: easing {easing} is not a brand curve")
        elif item.get("kind") in ("enter", "exit", "move") and used.rsplit(".", 1)[-1] != item["kind"]:
            if any(k.rsplit(".", 1)[-1] == item["kind"] for k in easings):
                problems.append(f"{name}: {item['kind']} animation uses the {used} curve")
    return problems


def check_voice(supers: list[str], tokens: brand_tokens.Tokens) -> list[str]:
    rules = tokens.rules.get("voice", {})
    problems = []
    for text in supers:
        for term in rules.get("bannedTerms", []):
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.I):
                problems.append(f"{text!r}: banned term {term!r}")
        for name in rules.get("spelling", []):
            for found in re.findall(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I):
                if found != name:
                    problems.append(f"{text!r}: write {name!r}, not {found!r}")
        words = len(text.split())
        if words > rules.get("maxWordsPerSuper", 10 ** 6):
            problems.append(f"{text!r}: {words} words, limit {rules['maxWordsPerSuper']}")
        if text.count("!") > rules.get("maxExclamations", 10 ** 6):
            problems.append(f"{text!r}: exclamation marks exceed {rules['maxExclamations']}")
        letters = [c for c in text if c.isalpha()]
        if rules.get("allowAllCaps") is False and len(letters) > 3 and all(c.isupper() for c in letters):
            problems.append(f"{text!r}: all capitals is not the brand voice")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint motion timing, easing and on-screen copy against brand rules.")
    parser.add_argument("file", help="JSON with fps, motion and supers")
    parser.add_argument("--tokens", required=True)
    args = parser.parse_args(argv)
    try:
        tokens = brand_tokens.load_valid(args.tokens)
        data = json.loads(Path(args.file).read_text(encoding="utf-8-sig"))
        problems = check_motion(data.get("motion", []), data.get("fps"), tokens)
        problems += check_voice(data.get("supers", []), tokens)
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    for line in problems:
        print("FAIL ", line)
    print(f"{len(problems)} problem(s) in {len(data.get('motion', []))} animation(s) "
          f"and {len(data.get('supers', []))} super(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
