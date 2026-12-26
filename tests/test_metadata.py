import base64
import struct
from io import BytesIO

import pytest
from mutagen.flac import Picture
from mutagen.ogg import OggPage
from mutagen.oggopus import OggOpus
from PIL import Image

from ytmusicdl import metadata
from ytmusicdl.metadata import embed_metadata


@pytest.fixture
def opus_file(tmp_path) -> str:
    """Minimal Opus file containing a single silent frame"""
    packets = [
        b"OpusHead" + struct.pack("<BBHIhB", 1, 2, 0, 48000, 0, 0),
        b"OpusTags" + struct.pack("<I", 4) + b"test" + struct.pack("<I", 0),
        b"\xfc\xff\xfe",
    ]
    file = tmp_path / "song.opus"
    with open(file, "wb") as f:
        for sequence, packet in enumerate(packets):
            page = OggPage()
            page.serial = 1
            page.sequence = sequence
            page.packets = [packet]
            page.first = sequence == 0
            page.last = sequence == len(packets) - 1
            page.position = 960 if page.last else 0
            f.write(page.write())
    return str(file)


@pytest.fixture
def opus_config(config):
    config.format = "opus"
    return config


def make_cover(format: str, size: tuple[int, int] = (40, 30)) -> bytes:
    output = BytesIO()
    Image.new("RGB", size, "red").save(output, format=format)
    return output.getvalue()


def read_picture(file: str) -> Picture:
    [data] = OggOpus(file)["metadata_block_picture"]
    return Picture(base64.b64decode(data))


def test_opus_full_metadata(opus_file, opus_config):
    song = {
        "title": "Song ă",
        "artists": [{"name": "A", "id": "a"}, {"name": "B", "id": "b"}],
        "year": "2020",
        "index": 2,
        "album": {
            "title": "Album",
            "artists": [{"name": "Various Artists", "id": "VARIOUS"}],
            "year": "2021",
            "total": 12,
        },
    }
    embed_metadata(opus_file, song, opus_config)

    assert dict(OggOpus(opus_file)) == {
        "title": ["Song ă"],
        "artist": ["A & B"],
        "date": ["2021"],
        "tracknumber": ["2"],
        "album": ["Album"],
        "albumartist": ["Various Artists"],
        "tracktotal": ["12"],
    }


def test_opus_title_only(opus_file, opus_config):
    embed_metadata(opus_file, {"title": "Song"}, opus_config)
    assert dict(OggOpus(opus_file)) == {"title": ["Song"]}


def test_opus_partial_album_uses_song_year(opus_file, opus_config):
    # Album data from a watch playlist only has an ID and a title
    song = {"title": "Song", "year": "2020", "album": {"id": "x", "title": "Album"}}
    embed_metadata(opus_file, song, opus_config)
    assert dict(OggOpus(opus_file)) == {
        "title": ["Song"],
        "date": ["2020"],
        "album": ["Album"],
    }


@pytest.mark.parametrize("format, mime", [("jpeg", "image/jpeg"), ("png", "image/png")])
def test_opus_album_cover(opus_file, opus_config, format, mime):
    cover = make_cover(format)
    song = {"title": "Song", "album": {"title": "Album", "cover_data": cover}}
    embed_metadata(opus_file, song, opus_config)

    picture = read_picture(opus_file)
    assert picture.data == cover
    assert picture.mime == mime
    assert picture.type == 3  # Front cover
    assert (picture.width, picture.height, picture.depth) == (40, 30, 24)


def test_opus_song_cover_takes_priority(opus_file, opus_config):
    song_cover = make_cover("png", (10, 10))
    song = {
        "title": "Song",
        "cover_data": song_cover,
        "album": {"title": "Album", "cover_data": make_cover("png")},
    }
    embed_metadata(opus_file, song, opus_config)
    assert read_picture(opus_file).data == song_cover


@pytest.mark.parametrize(
    "names, join, expected",
    [
        (["A"], True, ["A"]),
        (["A", "B"], True, ["A & B"]),
        (["A", "B", "C"], True, ["A, B & C"]),
        (["A", "B", "C"], False, ["A", "B", "C"]),
    ],
)
def test_opus_join_artists(opus_file, opus_config, names, join, expected):
    opus_config.metadata_join_artists = join
    artists = [{"name": name, "id": name} for name in names]
    song = {
        "title": "Song",
        "artists": artists,
        "album": {"title": "Album", "artists": artists},
    }
    embed_metadata(opus_file, song, opus_config)
    assert OggOpus(opus_file)["artist"] == expected
    assert OggOpus(opus_file)["albumartist"] == expected


class FakeMP4(dict):
    def save(self):
        pass


@pytest.fixture
def m4a_tags(monkeypatch) -> FakeMP4:
    """Stand-in for an M4A file, holding the tags written to it"""
    tags = FakeMP4()
    monkeypatch.setattr(metadata, "MP4", lambda file: tags)
    return tags


def test_m4a_joins_artists(m4a_tags, config):
    artists = [{"name": "A", "id": "a"}, {"name": "B", "id": "b"}]
    song = {
        "title": "Song",
        "artists": artists,
        "index": 2,
        "album": {"title": "Album", "artists": artists, "total": 12},
    }
    embed_metadata("song.m4a", song, config)
    assert m4a_tags["\xa9ART"] == ["A & B"]
    assert m4a_tags["aART"] == ["A & B"]
    assert m4a_tags["trkn"] == [(2, 12)]


# Regression: used to raise KeyError
def test_m4a_album_total_without_track_number(m4a_tags, config):
    song = {"title": "Song", "album": {"title": "Album", "total": 12}}
    embed_metadata("song.m4a", song, config)
    assert "trkn" not in m4a_tags


def test_m4a_explicit_and_compilation(m4a_tags, config):
    song = {
        "title": "Song",
        "explicit": True,
        "album": {"title": "Album", "compilation": True},
    }
    embed_metadata("song.m4a", song, config)
    assert m4a_tags["rtng"] == [1]
    assert m4a_tags["cpil"] is True


@pytest.mark.parametrize(
    "song",
    [
        {"title": "Song"},
        {"title": "Song", "explicit": False, "album": {"title": "A", "compilation": False}},
    ],
)
def test_m4a_not_explicit_or_compilation(m4a_tags, config, song):
    embed_metadata("song.m4a", song, config)
    assert "rtng" not in m4a_tags
    assert "cpil" not in m4a_tags


def test_genre(opus_file, opus_config, m4a_tags):
    song = {"title": "Song", "genre": "Drum & Bass"}
    embed_metadata(opus_file, song, opus_config)
    assert OggOpus(opus_file)["genre"] == ["Drum & Bass"]

    opus_config.format = "m4a"
    embed_metadata("song.m4a", song, opus_config)
    assert m4a_tags["\xa9gen"] == "Drum & Bass"


def test_release_date_and_disc(opus_file, opus_config, m4a_tags):
    song = {
        **{"title": "Song", "release_date": "2020-05-06", "disc": 1, "disc_total": 2},
        "album": {"title": "Album", "year": "2020"},
    }
    embed_metadata(opus_file, song, opus_config)
    tags = OggOpus(opus_file)
    assert tags["date"] == ["2020-05-06"]
    assert (tags["discnumber"], tags["disctotal"]) == (["1"], ["2"])

    opus_config.format = "m4a"
    embed_metadata("song.m4a", song, opus_config)
    assert m4a_tags["\xa9day"] == "2020-05-06"
    assert m4a_tags["disk"] == [(1, 2)]
