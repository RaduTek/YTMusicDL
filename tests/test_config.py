import json

import pytest

from ytmusicdl.config import Config


@pytest.fixture
def config_file(tmp_path):
    return tmp_path / "config.json"


def test_default_config_is_valid(config):
    config.validate()


def test_defaults_are_not_shared_between_instances():
    Config().urls.append("a")
    assert Config().urls == []


@pytest.mark.parametrize(
    "options",
    [
        {"cover_size": 50},
        {"archive_file": "archive.json", "auth_file": "auth.json"},
        {"quality": "high", "cookies_file": "cookies.txt"},
        {"quality": "high", "cookies_from_browser": "firefox"},
        {"ytdlp_config": {"proxy": "x"}},
    ],
)
def test_validate_accepts(options):
    Config(**options).validate()


@pytest.mark.parametrize(
    "options, error",
    [
        ({"format": "mp3"}, "'format': 'mp3', expected one of 'opus', 'm4a'"),
        ({"cover_size": "500"}, "'cover_size': '500', expected int"),
        ({"cover_size": True}, "expected int"),
        ({"verbose": 1}, "expected bool"),
        ({"log": 5}, "expected str or null"),
        ({"urls": "abc"}, "'urls'"),
        ({"urls": [1]}, "'urls'"),
        ({"cover_size": 49}, "Cover size"),
        ({"artist_releases": ["videos"]}, "'artist_releases'"),
        ({"artist_releases": []}, "must not be empty"),
        ({"download_limit": -1}, "Download limit"),
        ({"playlist_limit": 0}, "Playlist limit"),
        ({"genre_map": {"Pop": 1}}, "'genre_map' value for 'Pop'"),
        ({"downloads": ["abc"]}, "'downloads'"),
        ({"metadata": {"nope": "x"}}, "Unknown metadata 'nope'"),
        ({"metadata": {"genre": 5}}, "non-empty string"),
        ({"metadata": {"genre": " "}}, "non-empty string"),
        ({"archive_file": "archive.txt"}, "Archive file"),
        ({"auth_file": "auth.txt"}, "Auth file"),
        ({"quality": "high"}, "High quality"),
    ],
)
def test_validate_rejects(options, error):
    with pytest.raises(ValueError, match=error):
        Config(**options).validate()


def test_update_overrides_options_and_merges_urls():
    config = Config(urls=["a"])
    config.update(format="opus", urls=["b"])
    assert config == Config(format="opus", urls=["a", "b"])


def test_update_rejects_unknown_option(config):
    with pytest.raises(ValueError, match="nope"):
        config.update(format="opus", nope=1)
    assert config == Config()


def test_update_from_file(config, config_file):
    config_file.write_text(json.dumps({"format": "opus", "urls": ["b"]}))
    config.urls = ["a"]
    config.update_from_file(config_file)
    assert config == Config(format="opus", urls=["a", "b"])


def test_update_from_missing_file(config, config_file):
    with pytest.raises(FileNotFoundError):
        config.update_from_file(config_file)


@pytest.mark.parametrize(
    "content, error",
    [
        ("{not json", "Invalid JSON format"),
        ("[]", "must contain a JSON object"),
        ('{"format": "mp3"}', "Invalid configuration options"),
        ('{"nope": 1}', "Invalid configuration options"),
    ],
)
def test_update_from_invalid_file_changes_nothing(config, config_file, content, error):
    config_file.write_text(content)
    with pytest.raises(ValueError, match=error):
        config.update_from_file(config_file)
    assert config == Config()


@pytest.fixture
def toml_file(tmp_path):
    return tmp_path / "config.toml"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_update_from_toml_file(config, toml_file, encoding):
    content = """
    # Comment
    format = "opus"
    date_format = "%d-%m-%Y"
    base_path = 'C:\\Music'
    compilation_artists = ["Lăbel"]

    [ytdlp_config]
    proxy = "x"
    """
    toml_file.write_text(content, encoding=encoding)
    config.update_from_file(toml_file)
    assert config == Config(
        format="opus",
        base_path="C:\\Music",
        compilation_artists=["Lăbel"],
        ytdlp_config={"proxy": "x"},
    )


@pytest.mark.parametrize(
    "content, error",
    [
        ("format = opus", "Invalid TOML format"),
        ('format = "mp3"', "Invalid configuration options"),
        ("[nope]", "Invalid configuration options"),
    ],
)
def test_update_from_invalid_toml_file(config, toml_file, content, error):
    toml_file.write_text(content)
    with pytest.raises(ValueError, match=error):
        config.update_from_file(toml_file)
    assert config == Config()


def test_as_toml_can_be_loaded_again(toml_file):
    config = Config(
        base_path='C:\\Music "ă"\n\x7f',
        verbose=True,
        compilation_artists=["A", "B"],
        ytdlp_config={"a key": {"b": [1, 2.5, False]}, "proxy": "x"},
        downloads=[
            {"url": "PLa", "metadata": {"genre": "Drum & Bass"}},
            {"url": "PLb", "cover_size": 100},
        ],
    )
    toml_file.write_text(config.as_toml(), encoding="utf-8")
    loaded = Config()
    loaded.update_from_file(toml_file)
    assert loaded == config
