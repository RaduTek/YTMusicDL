import pytest
import requests

from ytmusicdl import itunes
from ytmusicdl.itunes import MAX_FAILURES, ITunesLookup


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
    """iTunes lookup with fake search results, which records the searches"""
    lookup = ITunesLookup()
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
    assert lookup.find_genre(song) == "Dance"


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
    assert lookup.find_genre(make_song()) is None


def test_prefers_same_version_then_same_album(lookup):
    song = make_song(id="x", compilation=True)
    song["album"]["title"] = "Album"
    lookup.results = [
        result("Remix", "Song (Remix)"),
        result("Other album", album="Hits"),
        result("Right"),
    ]
    assert lookup.find_genre(song) == "Right"


def test_album_is_only_looked_up_once(lookup):
    lookup.results = [result("Dance"), result("Dance", "Second")]
    assert lookup.find_genre(make_song(id="x", compilation=False)) == "Dance"
    assert lookup.find_genre(make_song("Second", id="x", compilation=False)) == "Dance"
    assert lookup.searches == ["Artist Song"]


def test_compilation_songs_are_looked_up_separately(lookup):
    lookup.results = [result("Dance"), result("Rock", "Second")]
    assert lookup.find_genre(make_song(id="x", compilation=True)) == "Dance"
    assert lookup.find_genre(make_song("Second", id="x", compilation=True)) == "Rock"


def test_stops_after_repeated_errors(lookup):
    lookup.results = requests.ConnectionError("offline")
    for _ in range(MAX_FAILURES + 2):
        assert lookup.find_genre(make_song()) is None
    assert len(lookup.searches) == MAX_FAILURES


def test_requests_are_spaced_out(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": []}

    delays = []
    monkeypatch.setattr(itunes.requests, "get", lambda *args, **kwargs: Response())
    monkeypatch.setattr(itunes.time, "sleep", delays.append)
    monkeypatch.setattr(itunes.time, "monotonic", lambda: 100)

    lookup = ITunesLookup()
    lookup.find_genre(make_song())
    lookup.find_genre(make_song("Second"))
    assert delays == [itunes.REQUEST_INTERVAL]


def details(title="Song", album="Album - Single", date="2020-05-06", **extra) -> dict:
    return {
        **result("Dance", title, album=album),
        "releaseDate": f"{date}T12:00:00Z",
        **{"discNumber": 2, "discCount": 3, "trackNumber": 4, "trackCount": 5},
        **{"collectionId": 1, "artworkUrl100": "https://x/100x100bb.jpg"},
        **extra,
    }


@pytest.mark.parametrize(
    "year, date, expected",
    [
        ("2020", "2020-05-06", "2020-05-06"),
        (2020, "2020-05-06", "2020-05-06"),
        (None, "2020-05-06", "2020-05-06"),
        ("2021", "2020-05-06", None),
        ("2020", "", None),
    ],
)
def test_release_date_must_match_year(lookup, year, date, expected):
    lookup.results = [details(date=date)]
    song = make_song(title="Song", year=year)
    lookup.add_details(song)
    assert song.get("release_date") == expected


def test_disc_is_only_used_for_the_same_album(lookup):
    lookup.results = [details(album="Hits", discNumber=1), details()]
    song = make_song()
    song["album"] = {"title": "Album"}
    lookup.add_details(song)
    assert (song["disc"], song["disc_total"]) == (2, 3)

    song = make_song()
    song["album"] = {"title": "Other"}
    lookup.add_details(song)
    assert "disc" not in song and "release_date" in song

    song = make_song()
    song["album"] = {"title": "Album"}
    lookup.add_details(song, disc=False)
    assert "disc" not in song


@pytest.mark.parametrize(
    "title, found, matches",
    [
        ("Song [X Remix] (feat. B)", "Song (feat. B) [X Remix]", True),
        ("Song (Official Video)", "Song", True),
        ("Song feat. B", "Song", True),
        ("Song", "Song (X Remix)", False),
        ("Song (X Remix)", "Song", False),
    ],
)
def test_details_need_the_same_version(lookup, title, found, matches):
    lookup.results = [details(found)]
    song = make_song(title)
    lookup.add_details(song)
    assert ("release_date" in song) == matches


def test_add_album_ignores_compilations(lookup):
    compilation = details(album="Hits", collectionArtistName="Various Artists")
    lookup.results = [compilation]
    song = make_song()
    lookup.add_album(song, 600)
    assert "album" not in song

    lookup.results.append(details())
    lookup.add_album(song, 600)
    assert song["index"] == 4
    assert song["album"] == {
        "id": "itunes_1",
        "title": "Album",
        "artists": song["artists"],
        "compilation": False,
        "total": 5,
        "year": "2020",
        "cover": "https://x/600x600bb.jpg",
    }


def test_a_song_is_only_searched_once(lookup):
    lookup.results = [details()]
    song = make_song()
    lookup.add_album(song, 600)
    lookup.add_details(song)
    assert lookup.find_genre(song) == "Dance"
    assert len(lookup.searches) == 1
