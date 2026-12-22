import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest


@pytest.fixture(autouse=True)
def no_real_agy(monkeypatch):
    """Tests never call the real agy CLI (network, minutes per call); tests that need it fake it."""
    from medianote_lib import agy_asr
    monkeypatch.setattr(agy_asr, "available", lambda: False)
