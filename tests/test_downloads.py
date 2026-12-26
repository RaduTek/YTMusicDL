import pytest

from ytmusicdl.config import Config
from ytmusicdl.downloads import parse_downloads
from ytmusicdl.presets import presets

PLAYLIST_URL = "https://music.youtube.com/playlist?list=PLa"


def parse(*downloads, **options):
    return parse_downloads(Config(downloads=list(downloads), **options))


def test_options_override_base_config():
    downloads = parse(
        {
            "url": PLAYLIST_URL,
            "cover_size": 100,
            "output_template": "preset:song_artist",
        },
        format="opus",
        cover_size=200,
    )
    config = downloads["PLa"].config
    assert config.format == "opus"
    assert config.cover_size == 100
    assert config.output_template == presets["output_template"]["song_artist"]


def test_metadata_is_inherited_and_overridden():
    downloads = parse(
        {"url": "PLa"},
        {"url": "PLb", "metadata": {"genre": "House"}},
        metadata={"genre": "Pop"},
    )
    assert downloads["PLa"].config.metadata == {"genre": "Pop"}
    assert downloads["PLb"].config.metadata == {"genre": "House"}


def test_genre_map_is_inherited():
    downloads = parse(
        {"url": "PLa", "genre_map": {"b": "2"}}, genre_map={"a": "1", "b": "1"}
    )
    assert downloads["PLa"].config.genre_map == {"a": "1", "b": "2"}


def test_last_definition_of_a_source_is_used():
    downloads = parse(
        {"url": PLAYLIST_URL, "cover_size": 100}, {"url": "PLa", "cover_size": 200}
    )
    assert list(downloads) == ["PLa"]
    assert downloads["PLa"].config.cover_size == 200


@pytest.mark.parametrize(
    "entry, error",
    [
        ({}, "Missing 'url'"),
        ({"url": "https://example.com"}, "Not a YouTube URL"),
        ({"url": "https://music.youtube.com/watch"}, "Missing 'v' parameter"),
        ({"url": "PLb", "nope": 1}, "Unknown option 'nope'"),
        ({"url": "PLb", "archive_file": "a.json"}, "can't be set for a single"),
        ({"url": "PLb", "cover_size": "100"}, "expected int"),
        ({"url": "PLb", "output_template": "{nope}.{ext}"}, "Unknown key 'nope'"),
        ({"url": "PLb", "metadata": {"nope": "x"}}, "Unknown metadata"),
        ({"url": "PLb", "metadata": "x"}, "'metadata'"),
        ({"url": "PLb", "name": 1}, "'name' must be"),
        ({"url": "PLb", "name": " "}, "'name' must be"),
        ({"url": "MPREb", "name": "x"}, "only be set for playlists"),
        (
            {"url": "https://music.youtube.com/playlist?list=OLAK5uy_a", "name": "x"},
            "only be set for playlists",
        ),
    ],
)
def test_invalid_download(entry, error):
    with pytest.raises(ValueError, match="Invalid download #2.*" + error):
        parse({"url": "PLa"}, entry)
