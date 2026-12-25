import re
import time
import unicodedata
import requests
from ytmusicdl.logger import get_logger
from ytmusicdl.types import Song

SEARCH_URL = "https://itunes.apple.com/search"

# Apple allows about 20 requests per minute
REQUEST_INTERVAL = 3

# Stop looking up genres after this many failed requests in a row
MAX_FAILURES = 3


def _normalize(text: str) -> str:
    """Simplify text for comparison, ignoring case, accents and punctuation"""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text.replace("&", " and ")))


def _base_title(title: str) -> str:
    """Remove extra information from a title, like '(feat. Artist)' or '[Remaster]'"""
    base = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", title)
    return _normalize(base) or _normalize(title)


class GenreLookup:
    """Finds the genre of songs using the iTunes Search API"""

    log = get_logger()

    def __init__(self):
        self._album_genres: dict[str, str] = {}
        self._last_request: float | None = None
        self._failures = 0

    def find(self, song: Song) -> str | None:
        """Find the genre of a song, or None if there is no confident match"""
        if self._failures >= MAX_FAILURES or not song.get("artists"):
            return None

        # Songs of an album usually share a genre, except for compilations
        album = song.get("album", {})
        album_id = album.get("id") if album.get("compilation") is False else None

        if album_id in self._album_genres:
            return self._album_genres[album_id]

        try:
            results = self._search(f"{song['artists'][0]['name']} {song['title']}")
            self._failures = 0
        except (requests.RequestException, ValueError) as e:
            self._failures += 1
            self.log.warning(f"Failed to look up genre for '{song['title']}': {e}")
            if self._failures >= MAX_FAILURES:
                self.log.warning("Too many errors, genres won't be looked up anymore.")
            return None

        genre = self._match(song, results)
        self.log.debug(f"Genre found for '{song['title']}': {genre}")

        if genre and album_id:
            self._album_genres[album_id] = genre

        return genre

    def _search(self, term: str) -> list[dict]:
        if self._last_request is not None:
            elapsed = time.monotonic() - self._last_request
            time.sleep(max(0, REQUEST_INTERVAL - elapsed))
        self._last_request = time.monotonic()

        response = requests.get(
            SEARCH_URL,
            params={"term": term, "entity": "song", "limit": 25},
            timeout=10,
        )
        response.raise_for_status()
        return response.json().get("results", [])

    @staticmethod
    def _match(song: Song, results: list[dict]) -> str | None:
        """Get the genre from the best result with the same artist and title"""
        artists = [_normalize(artist["name"]) for artist in song["artists"]]
        title = _normalize(song["title"])
        album = _normalize(song.get("album", {}).get("title", ""))

        best_genre, best_score = None, (False, False)

        for result in results:
            genre = result.get("primaryGenreName")
            result_artist = f" {_normalize(result.get('artistName', ''))} "
            result_title = result.get("trackName", "")

            if (
                not genre
                or not any(a and f" {a} " in result_artist for a in artists)
                or _base_title(result_title) != _base_title(song["title"])
            ):
                continue

            # Prefer the same version of the song, then the same album
            score = (
                _normalize(result_title) == title,
                bool(album) and _normalize(result.get("collectionName", "")) == album,
            )
            if best_genre is None or score > best_score:
                best_genre, best_score = genre, score

        return best_genre
