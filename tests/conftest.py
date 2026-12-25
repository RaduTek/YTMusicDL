import pytest

from ytmusicdl.config import Config


@pytest.fixture
def config() -> Config:
    """Fresh default configuration for each test"""
    return Config()
