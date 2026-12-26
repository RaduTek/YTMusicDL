import os

import pytest

from ytmusicdl.m3ufile import write_playlist_file


def make_playlist(*titles) -> dict:
    songs = [{"title": t, "duration": 10, "file": f"{t}.m4a"} for t in titles]
    return {"file": "Mix.m3u", "songs_data": songs}


@pytest.mark.parametrize(
    "titles, written",
    [
        (["Você", "B"], False),
        (["New", "Você", "B"], True),
        (["B"], True),
        (["B", "Você"], True),
    ],
)
def test_file_is_only_written_if_changed(tmp_path, titles, written):
    file = tmp_path / "Mix.m3u"
    assert write_playlist_file(tmp_path, make_playlist("Você", "B")) is True
    os.utime(file, (0, 0))

    assert write_playlist_file(tmp_path, make_playlist(*titles)) is written
    assert (file.stat().st_mtime != 0) is written

    expected = "".join(f"#EXTINF:10,{t}\n{t}.m4a\n" for t in titles)
    assert file.read_text(encoding="utf-8") == "#EXTM3U\n" + expected


def test_file_with_other_encoding_is_replaced(tmp_path):
    (tmp_path / "Mix.m3u").write_bytes(b"Voc\xea")
    assert write_playlist_file(tmp_path, make_playlist("A")) is True
