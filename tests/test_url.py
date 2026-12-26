import pytest

from ytmusicdl.url import get_source, parse_id, parse_url

BASE = "https://music.youtube.com/"


@pytest.mark.parametrize(
    "id, type, url",
    [
        ("dQw4w9WgXcQ", "watch", "watch?v=dQw4w9WgXcQ"),
        ("PLabc", "playlist", "playlist?list=PLabc"),
        ("LM", "playlist", "playlist?list=LM"),
        ("MPREb_abc", "album", "browse/MPREb_abc"),
        ("OLAK5uy_abc", "album", "browse/OLAK5uy_abc"),
        ("library_songs", "library_songs", "library/songs"),
        ("UC285VkDO4L7aMOiTrnzD8mw", "artist", "channel/UC285VkDO4L7aMOiTrnzD8mw"),
        # Video ID that looks like the start of a channel ID
        ("UC285VkDO4L", "watch", "watch?v=UC285VkDO4L"),
    ],
)
def test_parse_id(id, type, url):
    assert parse_id(id) == {"id": id, "type": type, "url": BASE + url}


def test_parse_id_liked_songs():
    assert parse_id("liked_songs") == {
        "id": "LM",
        "type": "playlist",
        "subtype": "liked_songs",
        "url": BASE + "playlist?list=LM",
    }


@pytest.mark.parametrize(
    "url, id, type",
    [
        (BASE + "watch?v=abc&list=PLx", "abc", "watch"),
        ("https://www.youtube.com/watch?v=abc", "abc", "watch"),
        ("https://youtu.be/abc?si=xyz", "abc", "watch"),
        (BASE + "playlist?list=PLabc", "PLabc", "playlist"),
        (BASE + "browse/MPREb_abc", "MPREb_abc", "album"),
        (
            BASE + "channel/UC285VkDO4L7aMOiTrnzD8mw?si=x",
            "UC285VkDO4L7aMOiTrnzD8mw",
            "artist",
        ),
    ],
)
def test_parse_url(url, id, type):
    assert parse_url(url) == {"url": url, "id": id, "type": type}


def test_parse_url_album_playlist_has_subtype():
    source = parse_url(BASE + "playlist?list=OLAK5uy_abc")
    assert source["type"] == "playlist"
    assert source["subtype"] == "album"


@pytest.mark.parametrize(
    "url, error",
    [
        ("https://example.com/watch?v=abc", "Not a YouTube URL"),
        (BASE + "explore", "Invalid YouTube Music URL"),
        (BASE + "channel", "Invalid YouTube Music URL"),
        (BASE + "watch", "Missing 'v' parameter"),
        (BASE + "playlist?v=x", "Missing 'list' parameter"),
        (BASE + "channel/abc", "Invalid YouTube Music URL"),
        (BASE, "Invalid YouTube Music URL"),
    ],
)
def test_parse_url_rejects_invalid(url, error):
    with pytest.raises(ValueError, match=error):
        parse_url(url)


def test_get_source_accepts_id_url_and_source():
    source = get_source("abc")
    assert get_source(source["url"]) == source
    assert get_source(source) is source


def test_get_source_checks_type():
    assert get_source("PLabc", "playlist")["id"] == "PLabc"
    with pytest.raises(ValueError, match="Invalid source type"):
        get_source("PLabc", "album")
