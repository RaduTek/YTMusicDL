import re
import time
import unicodedata

import requests

from ytmusicdl.logger import get_logger
from ytmusicdl.types import Album, Song

SEARCH_URL = "https://itunes.apple.com/search"

# Apple allows about 20 requests per minute
REQUEST_INTERVAL = 3

# Stop searching after this many failed requests in a row
MAX_FAILURES = 3


def _normalize(text: str) -> str:
    """Simplify text for comparison, ignoring case, accents and punctuation"""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text.replace("&", " and ")))


def _remove_featured(title: str) -> str:
    """Remove featured artists that are not in brackets"""
    return re.sub(r"\s(feat|ft)\.\s[^(\[]*", " ", title, flags=re.I)


def _base_title(title: str) -> str:
    """Remove extra information from a title, like '(feat. Artist)' or '[Remaster]'"""
    base = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", _remove_featured(title))
    return _normalize(base) or _normalize(title)


def _version_title(title: str) -> list[str]:
    """Get the words of a title, to compare if two songs are the same version.
    Only ignores featured artists, notes about videos and the order of words"""
    title = re.sub(
        r"[(\[]\s*(feat|ft|featuring|with|official|lyrics?|audio|video|music video"
        r"|visuali[sz]er)\b[^)\]]*[)\]]",
        " ",
        title,
        flags=re.I,
    )
    return sorted(_normalize(_remove_featured(title)).split())


def _album_title(result: dict) -> str:
    """Get the album title of a result, without the release type added by iTunes"""
    return re.sub(r" - (Single|EP)$", "", result.get("collectionName", ""))


def _is_same_album(song: Song, result: dict) -> bool:
    title = _normalize(song.get("album", {}).get("title", ""))
    return bool(title) and _normalize(_album_title(result)) == title


class ITunesLookup:
    """Finds information about songs using the iTunes Search API"""

    log = get_logger()

    def __init__(self):
        self._album_genres: dict[str, str] = {}
        self._last_request: float | None = None
        self._last_results: tuple[str, list[dict]] | None = None
        self._failures = 0

    def find_genre(self, song: Song) -> str | None:
        """Find the genre of a song, or None if there is no confident match"""

        # Songs of an album usually share a genre, except for compilations
        album = song.get("album", {})
        album_id = album.get("id") if album.get("compilation") is False else None

        if album_id in self._album_genres:
            return self._album_genres[album_id]

        results = [r for r in self._find_results(song) if r.get("primaryGenreName")]
        if not results:
            return None

        # Prefer the same version of the song, then the same album
        title = _normalize(song["title"])
        best = max(
            results,
            key=lambda r: (_normalize(r["trackName"]) == title, _is_same_album(song, r)),
        )
        genre = best["primaryGenreName"]
        self.log.debug(f"Genre found for '{song['title']}': {genre}")

        if album_id:
            self._album_genres[album_id] = genre

        return genre

    def add_details(self, song: Song, disc: bool = True) -> None:
        """Add the release date and disc number to a song, if there is a match"""
        results = self._find_versions(song)
        if not results:
            return

        best = max(results, key=lambda r: _is_same_album(song, r))

        # The date can be from an earlier release of the song, so it's only used
        # if it doesn't change the year
        date = best.get("releaseDate", "")[:10]
        year = song.get("album", {}).get("year") or song.get("year")
        if re.fullmatch(r"\d{4}-\d\d-\d\d", date) and (
            not year or str(year) == date[:4]
        ):
            song["release_date"] = date

        if disc and _is_same_album(song, best) and best.get("discNumber"):
            song["disc"] = best["discNumber"]
            song["disc_total"] = best.get("discCount") or best["discNumber"]

    def add_album(self, song: Song, cover_size: int) -> None:
        """Add the album to a song that doesn't have one, if there is a match.
        Compilations are ignored, as songs can be on many unrelated ones."""
        for result in self._find_versions(song):
            if not result.get("collectionName") or result.get("collectionArtistName"):
                continue

            album = Album(
                id=f"itunes_{result.get('collectionId')}",
                title=_album_title(result),
                artists=song["artists"],
                compilation=False,
            )
            if result.get("trackCount"):
                album["total"] = result["trackCount"]
            if result.get("releaseDate"):
                album["year"] = result["releaseDate"][:4]
            if result.get("artworkUrl100"):
                album["cover"] = result["artworkUrl100"].replace(
                    "100x100bb", f"{cover_size}x{cover_size}bb"
                )
            if result.get("trackNumber"):
                song["index"] = result["trackNumber"]

            song["album"] = album
            self.log.debug(f"Album found for '{song['title']}': {album['title']}")
            return

    def _find_versions(self, song: Song) -> list[dict]:
        """Find results that are the same version of a song, so no other remixes"""
        title = _version_title(song["title"])
        return [
            result
            for result in self._find_results(song)
            if _version_title(result["trackName"]) == title
        ]

    def _find_results(self, song: Song) -> list[dict]:
        """Find results with the same artist and title as a song"""
        if not song.get("artists"):
            return []

        artists = [_normalize(artist["name"]) for artist in song["artists"]]
        title = _base_title(song["title"])
        results = []

        for result in self._get_results(f"{song['artists'][0]['name']} {song['title']}"):
            result_artist = f" {_normalize(result.get('artistName', ''))} "
            if (
                any(a and f" {a} " in result_artist for a in artists)
                and _base_title(result.get("trackName", "")) == title
            ):
                results.append(result)

        return results

    def _get_results(self, term: str) -> list[dict]:
        """Search for a term, with the results of the last search kept"""
        if self._last_results and self._last_results[0] == term:
            return self._last_results[1]

        if self._failures >= MAX_FAILURES:
            return []

        try:
            results = self._search(term)
        except (requests.RequestException, ValueError) as e:
            self._failures += 1
            self.log.warning(f"Failed to search for '{term}' on iTunes: {e}")
            if self._failures >= MAX_FAILURES:
                self.log.warning("Too many errors, iTunes won't be used anymore.")
            return []

        self._failures = 0
        self._last_results = term, results
        return results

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
