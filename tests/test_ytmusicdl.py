import pytest

from ytmusicdl import ytmusicdl
from ytmusicdl.config import Config
from ytmusicdl.presets import presets


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Prevent the YouTube Music client from being created"""
    monkeypatch.setattr(ytmusicdl, "YTMusic", lambda **kwargs: None)


@pytest.mark.parametrize(
    "template", ["{song_id}.{ext}", *(f"preset:{p}" for p in presets["output_template"])]
)
def test_accepts_valid_template(template):
    ytmusicdl.YTMusicDL(Config(output_template=template))


@pytest.mark.parametrize("template", ["{song_titel}.{ext}", "{song_title}.m4a"])
def test_rejects_invalid_template(template):
    with pytest.raises(ValueError, match="Invalid output template"):
        ytmusicdl.YTMusicDL(Config(output_template=template))


def test_does_not_modify_given_config():
    config = Config()
    ytmusicdl.YTMusicDL(config)
    assert config == Config()
