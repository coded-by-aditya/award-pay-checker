import os
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
os.environ["RATES_DIR"] = str(FIXTURES / "rates")  # before app.handler is imported


@pytest.fixture
def tables():
    from app.rates import load_all

    return load_all(FIXTURES / "rates")
