import json

import pytest

from ytmusicdl.config import (
    default_config,
    different_to_default,
    import_config,
    update_config,
    validate_config,
)


def test_default_config_is_valid(config):
    validate_config(config)


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"cover_size": 50},
        {"archive_file": "archive.json", "auth_file": "auth.json"},
        {"quality": "high", "cookies_file": "cookies.txt"},
        {"quality": "high", "cookies_from_browser": "firefox"},
    ],
)
def test_validate_config_accepts(options):
    validate_config(options)


@pytest.mark.parametrize(
    "options",
    [
        {"format": "mp3"},
        {"cover_size": "500"},
        {"not_an_option": True},
        {"cover_size": 49},
        {"archive_file": "archive.txt"},
        {"auth_file": "auth.txt"},
        {"quality": "high"},
    ],
)
def test_validate_config_rejects(options):
    with pytest.raises(ValueError):
        validate_config(options)


def test_different_to_default(config):
    assert different_to_default(config) == {}
    config["format"] = "opus"
    config["urls"] = ["abc"]
    assert different_to_default(config) == {"format": "opus", "urls": ["abc"]}


def test_update_config_overrides_options_and_merges_urls():
    config = update_config(
        {"format": "m4a", "urls": ["a"]}, {"format": "opus", "urls": ["b"]}
    )
    assert config == {"format": "opus", "urls": ["a", "b"]}


def test_import_config(tmp_path):
    file = tmp_path / "config.json"
    file.write_text(json.dumps({"format": "opus"}))
    assert import_config(file) == {**default_config(), "format": "opus", "urls": []}


def test_import_config_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        import_config(tmp_path / "missing.json")


@pytest.mark.parametrize(
    "content, error",
    [
        ("{not json", "Invalid JSON format"),
        ('{"format": "mp3"}', "Invalid configuration options"),
    ],
)
def test_import_config_invalid(tmp_path, content, error):
    file = tmp_path / "config.json"
    file.write_text(content)
    with pytest.raises(ValueError, match=error):
        import_config(file)
