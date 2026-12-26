import pytest

from ytmusicdl.parsers import Parser
from ytmusicdl.types import VARIOUS_ARTISTS

THUMBNAILS = [{"url": "https://img/x=w60-h60-l90-rj", "width": 60, "height": 60}]
ARTIST = {"name": "Artist", "id": "a1"}


@pytest.fixture
def parser(config) -> Parser:
    return Parser(config)


def make_track(**overrides) -> dict:
    return {
        "videoId": "vid1",
        "title": "Track",
        "videoType": "MUSIC_VIDEO_TYPE_ATV",
        "artists": [ARTIST],
        "duration_seconds": 100,
        "trackNumber": 1,
        "album": "Album",
        **overrides,
    }


def make_album(**overrides) -> dict:
    return {
        "audioPlaylistId": "OLAK5uy_x",
        "title": "Album",
        "type": "Album",
        "year": "2021",
        "duration_seconds": 300,
        "trackCount": 1,
        "artists": [ARTIST],
        "thumbnails": THUMBNAILS,
        "tracks": [make_track()],
        **overrides,
    }


def make_playlist(**overrides) -> dict:
    return {
        "id": "PL1",
        "title": "Playlist",
        "duration_seconds": 100,
        "trackCount": 1,
        "thumbnails": THUMBNAILS,
        "tracks": [make_track()],
        **overrides,
    }


# Regression: some compilation albums have a null artists field (c5a22cd)
@pytest.mark.parametrize("artists", [None, []])
def test_album_without_artists_is_compilation(parser, artists):
    album = parser.parse_album_data(make_album(artists=artists), "MPRE1")
    assert album["artists"] == [VARIOUS_ARTISTS]
    assert album["compilation"] is True


def test_album_credited_to_various_artists_is_compilation(parser):
    artists = [{"name": "Various Artists", "id": None}]
    album = parser.parse_album_data(make_album(artists=artists), "MPRE1")
    assert album["compilation"] is True


@pytest.mark.parametrize(
    "names, expected",
    [
        (["various artists"], True),
        (["Some Label"], True),
        (["Artist", "SOME LABEL"], True),
        (["Artist"], False),
        (["Some Label Band"], False),
    ],
)
def test_configured_compilation_artists(parser, config, names, expected):
    config.compilation_artists = ["Some label"]
    artists = [{"name": name, "id": None} for name in names]
    album = parser.parse_album_data(make_album(artists=artists), "MPRE1")
    assert album["compilation"] is expected


@pytest.mark.parametrize("explicit", [True, False])
def test_explicit_flag(parser, explicit):
    song = parser.parse_track_song(make_track(isExplicit=explicit))
    assert song["explicit"] is explicit


def test_find_song_in_albumlist_copies_explicit(parser):
    album = make_album(tracks=[make_track(isExplicit=True)])
    album = parser.parse_album_data_list(album, "MPRE1")
    song = {"id": "vid2", "title": "Track", "type": "audio", "duration": 100}
    parser.find_song_in_albumlist(song, album)
    assert song["explicit"] is True


def test_parse_album_data(parser):
    assert parser.parse_album_data(make_album(), "MPRE1") == {
        "id": "MPRE1",
        "playlist_id": "OLAK5uy_x",
        "title": "Album",
        "type": "Album",
        "year": "2021",
        "duration": 300,
        "total": 1,
        "artists": [ARTIST],
        "cover": "https://img/x=s500",
        "compilation": False,
    }


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://img/x=s196", "https://img/x=s500"),
        ("https://img/x=w60-h60-l90-rj", "https://img/x=s500"),
    ],
)
def test_cover_art_resizes_known_urls(parser, url, expected):
    assert parser.parse_cover_art([{"url": url, "width": 60}]) == expected


@pytest.mark.parametrize(
    "widths, expected",
    [([100, 400, 800], "400.jpg"), ([600, 800], "800.jpg")],
)
def test_cover_art_picks_from_other_urls(parser, widths, expected):
    covers = [{"url": f"{w}.jpg", "width": w} for w in widths]
    assert parser.parse_cover_art(covers) == expected


def test_parse_album_track(parser):
    # Album name is a plain string on album tracks and is ignored
    assert parser.parse_track_song(make_track()) == {
        "id": "vid1",
        "title": "Track",
        "type": "audio",
        "duration": 100,
        "index": 1,
        "artists": [ARTIST],
    }


def test_parse_watch_playlist_track(parser):
    song = parser.parse_track_song(
        {
            "videoId": "vid1",
            "title": "Track",
            "videoType": "MUSIC_VIDEO_TYPE_OMV",
            "length": "3:25",
            "year": "2020",
            "thumbnail": THUMBNAILS,
            "album": {"id": "MPRE1", "name": "Album"},
            "artists": [ARTIST],
        }
    )
    assert song["type"] == "video"
    assert song["duration"] == 205
    assert song["year"] == "2020"
    assert song["cover"] == "https://img/x=s500"
    assert song["album"] == {"id": "MPRE1", "title": "Album"}


def test_track_without_video_id_is_unavailable(parser):
    song = parser.parse_track_song(make_track(videoId=None))
    assert song["id"].startswith("unknown_")
    assert song["type"] == "unavailable"


@pytest.mark.parametrize("video_type", [None, "SOMETHING_NEW"])
def test_unrecognised_video_type_is_unavailable(parser, video_type):
    song = parser.parse_track_song(make_track(videoType=video_type))
    assert song["type"] == "unavailable"


def test_album_list_includes_songs(parser):
    album = parser.parse_album_data_list(make_album(), "MPRE1")
    song = album["songs"]["vid1"]
    assert song["metadataFull"] is True
    assert song["source"]["url"] == "https://music.youtube.com/watch?v=vid1"


def test_playlist_author_and_visibility(parser):
    author = {"name": "Me", "id": "UC1"}
    playlist = parser.parse_playlist_data(make_playlist(author=author, privacy="PUBLIC"))
    assert playlist["authors"] == [author]
    assert playlist["visibility"] == "Public"


def test_playlist_includes_songs(parser):
    playlist = parser.parse_playlist_data(make_playlist())
    assert playlist["id"] == "PL1"
    assert playlist["total"] == 1
    assert list(playlist["songs"]) == ["vid1"]


@pytest.mark.parametrize("kind", ["album", "playlist"])
def test_unparseable_track_is_skipped(parser, kind):
    tracks = [make_track(videoId="bad", artists=[{}]), make_track()]
    if kind == "album":
        result = parser.parse_album_data_list(make_album(tracks=tracks), "MPRE1")
    else:
        result = parser.parse_playlist_data(make_playlist(tracks=tracks))
    assert list(result["songs"]) == ["vid1"]


def test_missing_tracks_raises(parser):
    album, playlist = make_album(), make_playlist()
    del album["tracks"], playlist["tracks"]
    with pytest.raises(ValueError, match="No tracks"):
        parser.parse_album_data_list(album, "MPRE1")
    with pytest.raises(ValueError, match="No tracks"):
        parser.parse_playlist_data(playlist)


def test_find_song_in_albumlist_replaces_entry(parser):
    album = parser.parse_album_data_list(make_album(), "MPRE1")
    song = {"id": "vid2", "title": "TRACK", "type": "video", "duration": 120}

    assert parser.find_song_in_albumlist(song, album) == 1
    assert song["index"] == 1
    assert list(album["songs"]) == ["vid2"]
    assert album["songs"]["vid2"]["duration"] == 120


def test_find_song_in_albumlist_not_found(parser):
    album = parser.parse_album_data_list(make_album(), "MPRE1")
    with pytest.raises(KeyError):
        parser.find_song_in_albumlist({"id": "x", "title": "Other"}, album)
