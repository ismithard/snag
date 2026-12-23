import json
from pathlib import Path

import pytest

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def ebay_json():
    return json.loads((FIX / "ebay_search.json").read_text())


@pytest.fixture
def posh_json():
    return json.loads((FIX / "poshmark_patagonia.json").read_text())
