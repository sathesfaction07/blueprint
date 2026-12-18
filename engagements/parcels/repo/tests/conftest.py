from pathlib import Path

import pytest

from parcel_desk import contract

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def agreed() -> contract.Contract:
    return contract.load(ROOT / "config" / "contract.yaml")
