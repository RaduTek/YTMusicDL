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
