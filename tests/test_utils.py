import pytest

from ytmusicdl.utils import (
    length_to_seconds,
    seconds_to_length,
    song_str,
    sourceable_str,
)


@pytest.mark.parametrize(
    "length, seconds", [("45", 45), ("3:25", 205), ("1:02:03", 3723)]
)
def test_length_to_seconds(length, seconds):
    assert length_to_seconds(length) == seconds


@pytest.mark.parametrize(
    "seconds, length", [(0, "00:00"), (205, "03:25"), (3723, "01:02:03")]
)
def test_seconds_to_length(seconds, length):
    assert seconds_to_length(seconds) == length


def test_string_representations(config):
    song = {"id": "x", "title": "Song", "artists": [{"name": "A"}, {"name": "B"}]}
    assert sourceable_str(song) == "'Song' (x)"
    assert song_str(song, config) == "Song - A; B"
