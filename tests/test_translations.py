"""Translation files must stay in sync."""

from __future__ import annotations

import json
from pathlib import Path

COMPONENT = Path(__file__).parents[1] / "custom_components" / "bwt_aqa_perla"


def _load(name: str) -> dict:
    return json.loads((COMPONENT / name).read_text(encoding="utf-8"))


def _keys(node: object, prefix: str = "") -> set[str]:
    if not isinstance(node, dict):
        return {prefix}
    keys: set[str] = set()
    for key, value in node.items():
        keys |= _keys(value, f"{prefix}.{key}" if prefix else key)
    return keys


def test_strings_are_the_english_translation() -> None:
    assert _load("strings.json") == _load("translations/en.json")


def test_german_and_english_have_the_same_keys() -> None:
    english = _keys(_load("translations/en.json"))
    german = _keys(_load("translations/de.json"))
    assert english - german == set()
    assert german - english == set()
