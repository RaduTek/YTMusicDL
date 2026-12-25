import pytest

from ytmusicdl.config import Config, default_config


@pytest.fixture
def config() -> Config:
    """Fresh default configuration for each test"""
    return default_config()
