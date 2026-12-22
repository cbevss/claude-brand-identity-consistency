import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for folder in ("scripts", "examples/shared"):
    sys.path.insert(0, str(ROOT / folder))

import tokens  # noqa: E402


@pytest.fixture(scope="session")
def brand():
    return tokens.load_valid(ROOT / "templates" / "brand.tokens.json")
