import pytest
import requests

from ytmusicdl import genres
from ytmusicdl.genres import MAX_FAILURES, GenreLookup


def make_song(title="Song", artists=("Artist",), **album) -> dict:
    song = {"title": title, "artists": [{"name": a, "id": a} for a in artists]}
    if album:
        song["album"] = album
    return song


def result(genre, title="Song", artist="Artist", album="Album") -> dict:
    return {
        "primaryGenreName": genre,
        "trackName": title,
        "artistName": artist,
        "collectionName": album,
    }


@pytest.fixture
def lookup(monkeypatch):
    """Genre lookup with fake search results, which records the searches"""
    lookup = GenreLookup()
    lookup.results = []
    lookup.searches = []

    def search(term):
        lookup.searches.append(term)
        if isinstance(lookup.results, Exception):
            raise lookup.results
        return lookup.results

    monkeypatch.setattr(lookup, "_search", search)
    return lookup


@pytest.mark.parametrize(
    "song, found",
    [
        (make_song("Tarantula"), result("Dance", "Tarantula (feat. Fresh)")),
        (make_song("Song (Official Video)"), result("Dance")),
        (make_song("D\u00e9j\u00e0 Vu!"), result("Dance", "deja vu")),
        (make_song(artists=["A", "B"]), result("Dance", artist="A & B")),
        (make_song("(Intro)"), result("Dance", "(Intro)")),
    ],
)
def test_matches(lookup, song, found):
    lookup.results = [found]
    assert lookup.find(song) == "Dance"


@pytest.mark.parametrize(
    "found",
    [
        result("Rock", "Other Song"),
        result("Rock", artist="Other"),
        # Only whole names count
        result("Rock", artist="Artistic"),
        result("Rock", "Artist", artist="Song"),
        {"trackName": "Song", "artistName": "Artist"},
    ],
)
def test_no_confident_match(lookup, found):
    lookup.results = [found]
    assert lookup.find(make_song()) is None


def test_prefers_same_version_then_same_album(lookup):
    song = make_song(id="x", compilation=True)
    song["album"]["title"] = "Album"
    lookup.results = [
        result("Remix", "Song (Remix)"),
        result("Other album", album="Hits"),
        result("Right"),
    ]
    assert lookup.find(song) == "Right"


def test_album_is_only_looked_up_once(lookup):
    lookup.results = [result("Dance"), result("Dance", "Second")]
    assert lookup.find(make_song(id="x", compilation=False)) == "Dance"
    assert lookup.find(make_song("Second", id="x", compilation=False)) == "Dance"
    assert lookup.searches == ["Artist Song"]


def test_compilation_songs_are_looked_up_separately(lookup):
    lookup.results = [result("Dance"), result("Rock", "Second")]
    assert lookup.find(make_song(id="x", compilation=True)) == "Dance"
    assert lookup.find(make_song("Second", id="x", compilation=True)) == "Rock"


def test_stops_after_repeated_errors(lookup):
    lookup.results = requests.ConnectionError("offline")
    for _ in range(MAX_FAILURES + 2):
        assert lookup.find(make_song()) is None
    assert len(lookup.searches) == MAX_FAILURES


def test_requests_are_spaced_out(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": []}

    delays = []
    monkeypatch.setattr(genres.requests, "get", lambda *args, **kwargs: Response())
    monkeypatch.setattr(genres.time, "sleep", delays.append)
    monkeypatch.setattr(genres.time, "monotonic", lambda: 100)

    lookup = GenreLookup()
    lookup.find(make_song())
    lookup.find(make_song())
    assert delays == [genres.REQUEST_INTERVAL]
