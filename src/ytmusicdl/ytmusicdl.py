import copy
import random
import time
import traceback
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from ytmusicapi import YTMusic
from ytmusicapi.exceptions import YTMusicUserError

import ytmusicdl.url as url
import ytmusicdl.utils as utils
from ytmusicdl.archive import Archive, playlist_to_archive
from ytmusicdl.config import Config
from ytmusicdl.download import Downloader, DownloadStopped
from ytmusicdl.downloads import Download, parse_downloads
from ytmusicdl.itunes import ITunesLookup
from ytmusicdl.logger import CustomLogger, init_logger, print_stats, print_versions
from ytmusicdl.m3ufile import write_playlist_file
from ytmusicdl.metadata import embed_metadata
from ytmusicdl.parsers import Parser
from ytmusicdl.presets import fill_presets
from ytmusicdl.template import (
    check_template,
    parse_template,
    sanitize_path,
    sanitize_value,
)
from ytmusicdl.types import (
    VARIOUS_ARTISTS,
    Album,
    AlbumList,
    Artist,
    ArtistRelease,
    PlayList,
    Song,
    SongResult,
    Source,
    artist_releases,
    is_sourceable,
)


class DownloadLimitReached(DownloadStopped):
    """Raised instead of downloading a song when the download limit is reached"""


class UnexpectedResponse(Exception):
    """Raised when a response from YouTube Music doesn't have the expected data"""


# Seconds to wait before each retry of a failed request to YouTube Music
RETRY_DELAYS = (1, 3)


class YTMusicDL:
    """YouTube Music Downloader class"""

    album_data_cache: dict = {}
    config: Config
    last_raw_data = None
    log: CustomLogger
    ytmusic: YTMusic
    ytmusic_auth: YTMusic | None = None
    print_complete_message: bool = True
    base_path: Path = Path(".")
    # Result for each song ID in the current run, without failed songs
    results: dict[str, SongResult]

    # Components
    parser: Parser
    downloader: Downloader
    downloads: dict[str, Download]
    itunes: ITunesLookup
    archive: Archive | None = None

    def __init__(self, config: Config | None = None):
        """Create a new YTMusicDL object"""

        # Copy the configuration, so the caller's object is not modified
        self.config = replace(config) if config else Config()
        self.config.validate()

        # Set up logger
        self.log = init_logger(self.config)
        print_versions()

        self.base_path = Path(self.config.base_path).resolve()
        self.log.debug(f"Base path: {self.base_path}")

        # Replace preset placeholders
        fill_presets(self.config)

        try:
            check_template(self.config.output_template)
        except ValueError as e:
            raise ValueError(
                f"Invalid output template '{self.config.output_template}': {e}"
            ) from None

        # Downloads that have their own options, by source ID
        self.downloads = parse_downloads(self.config)

        # Spawn a ytmusicapi object
        self.ytmusic = YTMusic()

        # Spawn a separate ytmusicapi object for authenticated requests
        if self.config.auth_file:
            self.log.debug(f"Using auth file: {self.config.auth_file}")
            auth_file = Path(self.config.auth_file).expanduser().resolve()
            self.ytmusic_auth = YTMusic(auth=str(auth_file))

        self.parser = Parser(self.config)
        self.downloader = Downloader(self.config)
        self.itunes = ITunesLookup()
        self.results = {}

        if self.config.archive_file:
            # Absolute paths are not affected by the base path
            archive_file = self.base_path / self.config.archive_file
            self.archive = Archive(archive_file)
            self.log.debug(f"Archive file: {archive_file}")

    @contextmanager
    def _use_download_config(self, download: Download | None):
        """Temporarily use the configuration of a download, if there is one"""
        if not download:
            yield
            return

        previous = self.config, self.parser, self.downloader, self.album_data_cache

        self.config = download.config
        self.parser = Parser(self.config)
        self.downloader = Downloader(self.config)
        # Cached albums depend on the configuration (cover, compilation artists)
        self.album_data_cache = {}

        try:
            yield
        finally:
            self.config, self.parser, self.downloader, self.album_data_cache = previous

    def _request(self, method: Callable[..., Any], *args, **kwargs) -> Any:
        """Call a ytmusicapi method, and retry if it fails, as YouTube Music sometimes
        returns errors or incomplete responses for things that exist"""
        for delay in (*RETRY_DELAYS, None):
            try:
                return method(*args, **kwargs)
            except YTMusicUserError:
                raise
            except Exception as e:
                # Errors about missing keys contain the whole response
                message = str(e)
                if len(message) > 300:
                    message = message[:300] + "..."
                self.log.debug(f"Request failed: {type(e).__name__}: {message}")

                if delay is None:
                    if isinstance(e, (LookupError, TypeError, AttributeError)):
                        raise UnexpectedResponse(
                            "YouTube Music didn't return the expected data. "
                            "It may be private, deleted or temporarily unavailable."
                        ) from None
                    raise

                self.log.debug(f"Trying again in {delay} seconds...")
                time.sleep(delay)

    def _cooldown(self, ratio: int = 1):
        """Cooldown function to prevent hitting API limits"""
        if self.config.cooldown_duration > 0:
            duration = random.randint(
                self.config.cooldown_duration // 2,
                self.config.cooldown_duration,
            ) // ratio
            self.log.debug(
                f"Sleeping for {duration} seconds..."
            )
            time.sleep(duration)

    def find_audio_counterpart(self, song: Song, album: Album | None = None) -> str:
        """Find the audio counterpart of a music video song\n
        Workaround for free accounts, as YTM API forces music videos for songs in album playlists\n
        This is done by searching for the song on YTM and picking the matching result\n
        Only downside is that it takes a few seconds to fetch the data"""
        artist = song["artists"][0]["name"]

        # Search for the song on YouTube Music
        # Filter for audio only tracks
        self.last_raw_data = results = self._request(self.ytmusic.search,
            f"{song["title"]} {artist}", filter="songs", ignore_spelling=True
        )

        if len(results) > 0:
            if album is None:
                # No album ID provided, return the first result
                return results[0]["videoId"]

            for result in results:
                # Find song by search and match the album ID
                if album["id"] == result["album"]["id"]:
                    return result["videoId"]

            for result in results:
                # Try to match the song by the name and album name
                if (
                    str(result["title"]).lower() == song["title"].lower()
                    and str(result["album"]["name"]).lower() == album["title"].lower()
                ):
                    return result["videoId"]

        raise RuntimeError(
            f"Could not find audio counterpart for song '{song["title"]}'"
        )

    def get_last_raw_data(self):
        """Return the last fetched data from YouTube Music\n
        Only for testing purposes, do not use as a reliable data source"""
        return self.last_raw_data

    def get_album_id_from_playlist(self, playlist_id: str):
        """Get the album browseId from a playlist browseId"""
        return self._request(self.ytmusic.get_album_browse_id, playlist_id)

    def __get_album_audio_counterparts(self, album: AlbumList):
        """Find audio counterparts for each song in an album"""

        # Check if the album is already audio
        if all(
            song.get("type", "unavailable") == "audio"
            for song in album["songs"].values()
        ):
            return

        items = self.downloader.get_playlist_items(
            f"https://youtube.com/playlist?list={album['playlist_id']}"
        )

        updated_songs = {}

        for idx, song in enumerate(album["songs"].values()):
            if not song["id"] or not song["source"]:
                # If song does not have an ID or source, skip it
                self.log.warning(
                    f"Skipping song '{song["title"]}' with missing ID or source."
                )
                continue
            if song["type"] == "audio":
                updated_songs[song["id"]] = song
                continue

            audio_id = items[idx]["id"]
            song["id"] = audio_id
            song["type"] = "audio"
            song["source"] = items[idx]["source"]
            updated_songs[audio_id] = Song(**song)

        album["songs"] = updated_songs

    def __get_album_info(self, source: Source | str, songs: bool) -> Album | AlbumList:
        """Get metadata for album source with or without songs"""

        source = url.get_source(source)

        browse_id = source["id"]
        playlist_id = None

        if source["type"] == "playlist" and "subtype" in source and source["subtype"] == "album":
            playlist_id = browse_id
            browse_id = self.get_album_id_from_playlist(browse_id)
            if not browse_id:
                raise ValueError(
                    f"Could not find album browseId for playlist: {playlist_id}"
                )
        elif source["type"] != "album":
            raise ValueError(
                f"Invalid source type: '{source['type']}', expected type 'album' or 'playlist' with subtype 'album'."
            )

        data = None
        album = None

        if browse_id in self.album_data_cache:
            # Retrieve album data from runtime cache
            album = self.album_data_cache[browse_id]
            self.log.debug(f"Retrieved album data from cache for browseId: {browse_id}")
        else:
            self.log.debug(f"Fetching album data for browseId: {browse_id}")

            if self.ytmusic_auth and self.config.use_auth_for_album_data:
                # Use authenticated YTMusic instance if available
                # So we get songs instead of music videos in album playlist (if the auth account has Premium)
                self.log.debug(
                    "Using authenticated YTMusic instance to get album data..."
                )
                self.last_raw_data = data = self._request(self.ytmusic_auth.get_album, browse_id)
            else:
                self.last_raw_data = data = self._request(self.ytmusic.get_album, browse_id)

            # Parse raw data from API
            album = self.parser.parse_album_data_list(data, browse_id)

            album["source"] = source
            if playlist_id:
                album["playlist_id"] = playlist_id

            # Replace video versions with audio versions
            if self.config.album_song_instead_of_video:
                self.__get_album_audio_counterparts(album)

            # Add album to cache, so it won't need to be loaded from the server again
            self.album_data_cache[browse_id] = album

        # Remove songs field if required
        if not songs:
            album_only = copy.copy(album)
            album_only.pop("songs")
            return Album(**album_only) #type: ignore

        return album

    def get_album_info(self, source: Source | str) -> Album:
        """Get metadata for album source"""

        return self.__get_album_info(source, False)

    def get_album_list(self, source: Source | str) -> AlbumList:
        """Get metadata for album source, including songs"""

        return self.__get_album_info(source, True) #type: ignore

    def get_song_info(self, source: Source | str) -> Song:
        """Get metadata for song source"""

        self.log.debug(f"Fetching song info for source: {source}")

        source = url.get_source(source)
        id = source["id"]

        self.last_raw_data = data = self._request(self.ytmusic.get_watch_playlist, id, limit=2)

        if not data or "tracks" not in data or not isinstance(data["tracks"], list) or len(data["tracks"]) == 0:
            raise ValueError(f"Could not find song info for source: {source}")

        song = self.parser.parse_track_song(data["tracks"][0])
        song["source"] = source
        song["metadataFull"] = False

        return song

    def get_song_with_album(self, source: Source | str) -> Song:
        """Get metadata for song source, including album data and song index"""

        self.log.debug(f"Fetching song info with album data for source: {source}")

        song = self.get_song_info(source)

        if "album" not in song:
            return song

        album_id = song["album"]["id"]
        album = self.get_album_list(album_id)

        song["album"] = album

        if song["id"] in album["songs"]:
            # Get data that is only available in the album list
            album_song = album["songs"][song["id"]]
            song["index"] = album_song["index"]
            if "explicit" in album_song:
                song["explicit"] = album_song["explicit"]
        else:
            # Try to find the song in the album song list by track name
            # Unlikely to reach this point
            self.parser.find_song_in_albumlist(song)

        song["metadataFull"] = True
        return song

    def get_playlist_info(self, source: Source | str) -> PlayList:
        """Get metadata for playlist source"""

        source = url.get_source(source, "playlist")

        if source["id"] == "LM" and not self.ytmusic_auth:
            raise ValueError("You must provide an auth file to download liked songs.")

        self.log.debug(f"Fetching playlist info for source: {source}")

        limit = self.config.playlist_limit
        try:
            data = self._request(self.ytmusic.get_playlist, source["id"], limit=limit)
        except Exception:
            if not self.ytmusic_auth:
                raise
            self.log.debug(
                "Trying to fetch playlist with authenticated YTMusic instance..."
            )
            data = self._request(
                self.ytmusic_auth.get_playlist, source["id"], limit=limit
            )
        self.last_raw_data = data

        # Songs are fetched in pages, so there can be more of them than the limit
        data["tracks"] = data["tracks"][:limit]

        playlist = self.parser.parse_playlist_data(data)
        playlist["source"] = source

        return playlist

    def _get_genre(self, song: Song) -> str | None:
        """Get the genre from the configuration, or look it up if it isn't set"""
        if "genre" in self.config.metadata:
            return self.config.metadata["genre"]
        if self.config.genre_lookup:
            genre = self.itunes.find_genre(song)
            if genre:
                genre_map = {k.casefold(): v for k, v in self.config.genre_map.items()}
                return genre_map.get(genre.casefold(), genre)
        return None

    def _override_album(self, song: Song):
        """Apply the album and album artist from the metadata option to a song"""
        title = self.config.metadata.get("album")
        artist = self.config.metadata.get("album_artist")

        if not title and not (artist and "album" in song):
            return

        # The album can be shared with other songs, so it must not be modified
        song["album"] = album = copy.copy(song.get("album", {}))

        if title:
            album["title"] = title

            if "playlist" in song:
                # The playlist is used as the album, so number the songs by it
                song["index"] = song["playlist_index"]
                album["total"] = len(song["playlist"]["songs"])

        if artist:
            is_various = artist.strip().casefold() == VARIOUS_ARTISTS["name"].casefold()
            album["artists"] = [
                VARIOUS_ARTISTS if is_various else Artist(name=artist, id="")
            ]
            album["compilation"] = self.parser.is_compilation(album["artists"])

    def _is_available(self, song: Song) -> bool:
        """Check if a song from a list can be downloaded, with a warning if it can't"""
        # The parser generates an ID for songs that don't have one
        if not song["id"].startswith("unknown_"):
            return True

        self.results[song["id"]] = "unavailable"
        self.log.warning(
            f"Skipping '{song['title']}', it's not available on YouTube Music."
        )
        return False

    def _log_finished(self, kind: str, name: str, failed: int):
        """Log the end of a download with multiple songs or releases"""
        if failed:
            self.log.warning(f"Finished {kind}: {name}, but {failed} failed.")
        else:
            self.log.success(f"Downloaded {kind}: {name}")

    def download_song(self, song: Song | Source | str) -> str:
        """Download a song from a source to the output path"""

        if isinstance(song, str):
            song = url.get_source(song)

        if self.archive and self.archive.song_exists(song["id"]):
            self.results.setdefault(song["id"], "existing")
            song_archived = self.archive.get_song(song["id"])
            if not self.config.hide_archive_message:
                self.log.info(
                    f"Song '{song_archived["title"]}' already exists in archive, skipping download."
                )
            return song_archived["file"]

        limit = self.config.download_limit
        new_songs = sum(
            result in ("downloaded", "simulated") for result in self.results.values()
        )
        if limit and new_songs >= limit:
            raise DownloadLimitReached(f"Download limit reached ({limit}).")

        if is_sourceable(song):
            song = cast(Song, song)
        else:
            self.log.status("Loading song info...")
            source = cast(Source, song)
            if self.config.song_full_metadata:
                song = self.get_song_with_album(source)
            else:
                song = self.get_song_info(source)

        if self.config.song_full_metadata and not song.get("metadataFull", False):
            song_extra = self.get_song_with_album(song["source"])
            song.update(song_extra)

        custom_album = "album" in self.config.metadata

        if self.config.itunes_lookup and "album" not in song and not custom_album:
            # The album is needed for the file name
            self.itunes.add_album(song, self.config.cover_size)

        self._override_album(song)

        self._cooldown(2)

        self.log.status(f"Downloading song: {utils.sourceable_str(song)}...")

        output_file = parse_template(self.config.output_template, song, self.config)
        output_path = self.base_path / output_file

        if output_path.exists():
            if self.config.skip_existing:
                self.log.info(
                    f"File '{output_file}' already exists, skipping download."
                )
                self.results.setdefault(song["id"], "existing")
                if self.archive:
                    self.archive.add_song(
                        song_id=song["id"],
                        title=utils.song_str(song, self.config),
                        duration=song["duration"],
                        file_path=output_file,
                        exception_on_exists=False,
                    )
                return str(output_path)

            self.log.warning(f"File '{output_file}' already exists, overwriting.")
            if output_path.is_dir():
                output_path.rmdir()
            else:
                output_path.unlink()

        try:

            if self.config.skip_download:
                self.log.debug(
                    "Skipped audio download (--skip-download option enabled)."
                )
            else:
                if "album" in song and "cover" in song["album"]:
                    self.downloader.download_cover(song["album"])
                elif "cover" in song:
                    self.downloader.download_cover(song)

                self.downloader.download_audio(song, str(output_path))

                if self.config.itunes_lookup:
                    # Discs of the original album don't apply to a custom one
                    self.itunes.add_details(song, disc=not custom_album)

                genre = self._get_genre(song)
                if genre:
                    song["genre"] = genre

                embed_metadata(str(output_path), song, self.config)

        except Exception:
            # Cleanup if error occurs
            if output_path.exists():
                self.log.info("Cleaning up failed download...")
                output_path.unlink()
            raise

        if self.archive:
            self.archive.add_song(
                song_id=song["id"],
                title=utils.song_str(song, self.config),
                duration=song["duration"],
                file_path=output_file,
            )

        if self.config.skip_download:
            self.results.setdefault(song["id"], "simulated")
            self.log.info(f"Skipped audio of {utils.sourceable_str(song)}")
        else:
            self.results[song["id"]] = "downloaded"
            self.log.success(f"Downloaded {utils.sourceable_str(song)}")

        self._cooldown()

        return str(output_path)

    def get_artist_releases(
        self, source: Source | str
    ) -> tuple[str, dict[ArtistRelease, list[str]]]:
        """Get the name of an artist and the album IDs of their releases, by type"""

        source = url.get_source(source, "artist")

        self.log.debug(f"Fetching artist info for source: {source}")

        try:
            self.last_raw_data = artist = self._request(self.ytmusic.get_artist, source["id"])
        except UnexpectedResponse:
            raise ValueError(f"'{source['id']}' is not a YouTube Music artist.") from None

        releases = {}

        # Always start with albums, so songs on singles can be compared to them
        for release_type in artist_releases:
            if release_type not in self.config.artist_releases:
                continue

            section = artist.get(release_type) or {}
            items = section.get("results", [])

            if section.get("browseId") and section.get("params"):
                # The artist page only shows some of the releases
                items = self._request(self.ytmusic.get_artist_albums,
                    section["browseId"], section["params"], limit=None
                )

            ids = [item["browseId"] for item in items if item.get("browseId")]
            releases[release_type] = list(dict.fromkeys(ids))

        return artist["name"], releases

    def download_artist(self, source: Source | str):
        """Download the albums and singles of an artist\n
        Songs from singles are skipped if a song with the same title was on an album"""

        self.log.status("Loading artist info...")
        name, releases = self.get_artist_releases(source)

        counts = ", ".join(f"{len(ids)} {type}" for type, ids in releases.items())
        self.log.info(f"Downloading artist: '{name}' ({counts})...")

        album_titles = set()
        failed = 0

        for release_type, album_ids in releases.items():
            for album_id in album_ids:
                try:
                    if release_type == "albums":
                        album_titles |= self.download_album(album_id)
                    else:
                        self.download_album(album_id, skip_titles=album_titles)
                except (KeyboardInterrupt, DownloadStopped):
                    raise
                except Exception as e:
                    failed += 1
                    self.log.error(f"Failed to download release: {album_id}\n{e}")
                    self.log.debug(traceback.format_exc())
                    continue

        self._log_finished("artist", f"'{name}'", failed)

    def download_album(
        self,
        album: AlbumList | Source | str,
        skip_titles: set[str] | frozenset[str] = frozenset(),
    ) -> set[str]:
        """Download all songs in an album, except for songs in skip_titles\n
        Returns the titles of the songs that are now available, in lower case"""

        if isinstance(album, dict) and "title" in album:
            album = cast(AlbumList, album)
        else:
            album = cast(Source | str, album)
            try:
                source = url.get_source(album, "album")
            except ValueError:
                try:
                    source = url.get_source(album, "playlist")
                except ValueError:
                    raise ValueError(
                        f"Invalid source type for album: {album}. Expected 'album' or 'playlist'."
                    ) from None

            self.log.status("Loading album info...")
            album = self.get_album_list(source)

        self._cooldown()

        songs = []
        for song in album["songs"].values():
            if song["title"].casefold() in skip_titles:
                self.log.info(
                    f"Skipping '{song['title']}' from '{album['title']}', already on an album."
                )
            else:
                songs.append(song)

        titles = set()
        failed = 0
        if not songs:
            return titles

        self.log.info(
            f"Downloading album: {utils.sourceable_str(album)} ({len(songs)} songs)..."
        )

        for song in songs:
            if not self._is_available(song):
                continue
            try:
                dl_song = Song(**song)
                dl_song["album"] = album
                self.download_song(dl_song)
                titles.add(song["title"].casefold())
            except (KeyboardInterrupt, DownloadStopped):
                raise
            except Exception as e:
                failed += 1
                self.log.error(
                    f"Failed to download song: {utils.sourceable_str(song)}"
                )
                if "ERROR" not in str(e):
                    self.log.error(e)
                self.log.debug(traceback.format_exc())
                continue

        self._log_finished("album", utils.sourceable_str(album), failed)

        return titles

    def download_playlist(self, playlist: PlayList | Source | str):
        """Download all songs in a playlist"""
        if isinstance(playlist, dict) and "title" in playlist:
            playlist = cast(PlayList, playlist)
        else:
            source = url.get_source(cast(Source | str, playlist), "playlist")

            self.log.status("Loading playlist info...")
            playlist = self.get_playlist_info(source)

        songs = dict(playlist["songs"]).values()
        downloaded = {}
        cancel_after = None
        failed = 0

        self._cooldown()

        self.log.info(
            f"Downloading playlist: {utils.sourceable_str(playlist)} ({len(songs)} songs)..."
        )

        for index, song in enumerate(songs, start=1):
            if not self._is_available(song):
                continue
            if cancel_after and not (
                self.archive and self.archive.song_exists(song["id"])
            ):
                continue
            try:
                dl_song = Song(**song)
                dl_song["playlist"] = playlist
                dl_song["source"] = url.get_source(dl_song["id"])
                dl_song["playlist_index"] = index

                file = self.download_song(dl_song)

                downloaded[dl_song["id"]] = file
            except KeyboardInterrupt as e:
                self.log.warning("Download interrupted by user.")
                cancel_after = e
                break
            except DownloadStopped as e:
                # Songs that are already in the archive still belong in the playlist
                cancel_after = e
                if not self.archive:
                    break
            except Exception as e:
                failed += 1
                self.log.error(
                    f"Failed to download song: {utils.sourceable_str(song)}\n{e}"
                )
                self.log.debug(traceback.format_exc())
                continue

        # The name set for the download overrides the playlist's title
        download = self.downloads.get(playlist["source"]["id"])
        name = (download and download.name) or playlist["title"]
        playlist_file = sanitize_path(
            f"{sanitize_value(name, self.config)}.{self.config.playlist_extension}",
            self.config,
        )

        # The rest of the songs are not known if the download stopped early, so a
        # playlist that was already saved must not be replaced with a shorter one
        is_incomplete = isinstance(cancel_after, KeyboardInterrupt) or (
            cancel_after and not self.archive
        )
        keep_existing = is_incomplete and (
            (self.base_path / playlist_file).exists()
            or (self.archive and self.archive.playlist_exists(playlist["id"]))
        )
        if keep_existing:
            self.log.info("Keeping the playlist as it was before this download.")

        if self.archive and not keep_existing:
            self.archive.add_playlist(
                playlist_id=playlist["id"],
                title=playlist["title"],
                file_path=playlist_file,
                song_ids=downloaded.keys(),
            )

        # Write the playlist file
        if self.config.write_playlist_file and downloaded and not keep_existing:
            self.log.status("Writing playlist file...")
            try:
                archive_playlist = None
                if self.archive:
                    archive_playlist = self.archive.get_playlist_with_songs(
                        playlist["id"]
                    )
                else:
                    archive_playlist = playlist_to_archive(
                        playlist, downloaded, playlist_file
                    )
                written = write_playlist_file(self.base_path, archive_playlist)
            except Exception as e:
                self.log.error(f"Failed to write playlist file: {e}")
                self.log.debug(traceback.format_exc())
            else:
                if written:
                    self.log.success("Playlist file written successfully.")
                else:
                    self.log.info("Playlist file is already up to date.")

        if cancel_after:
            raise cancel_after

        self._log_finished("playlist", utils.sourceable_str(playlist), failed)

    def download_library_songs(self):
        """Download all songs from the user's library"""

        if not self.ytmusic_auth:
            raise ValueError("You must provide an auth file to download library songs.")

        self.log.status("Loading library songs...")

        songs = self._request(self.ytmusic_auth.get_library_songs,
            self.config.library_songs_limit, order=self.config.library_order
        )

        self.log.status("Parsing song entries...")
        songs = [self.parser.parse_track_song(song) for song in songs]

        playlist = PlayList(
            id="library_songs",
            title="Library Songs",
            source=url.get_source("library_songs"),
            songs={song["id"]: song for song in songs},
        )

        self.download_playlist(playlist)

    def download(self, source: Source | str):
        """Download from a source, using its own options if it has any"""

        source = url.get_source(source)

        with self._use_download_config(self.downloads.get(source["id"])):
            self._download_source(source)

    def _download_source(self, source: Source):
        """Download from a source with the current configuration"""

        if source["type"] == "album" or (
            "subtype" in source and source["subtype"] == "album"
        ):
            self.download_album(source)
        elif source["type"] == "watch":
            self.download_song(source)
        elif source["type"] == "playlist":
            self.download_playlist(source)
        elif source["type"] == "artist":
            self.download_artist(source)
        elif source["type"] == "library_songs":
            self.download_library_songs()
        else:
            raise ValueError(f"Invalid source type: {source['type']}")

    def download_many(self, sources: list[Source | str]) -> bool:
        """Download from multiple sources\n
        Returns False if there were any errors, or if it was interrupted"""

        if len(sources) == 0:
            self.log.warning("No sources provided for download.")
            return True

        self.results = {}
        self.log.counting_handler.reset_counts()
        interrupted = False

        try:
            for source in sources:
                try:
                    self.download(source)
                except (KeyboardInterrupt, DownloadStopped):
                    raise
                except Exception as e:
                    self.log.error(f"Failed to download source: {source}\n{e}")
                    self.log.debug(traceback.format_exc())
                    continue
        except KeyboardInterrupt:
            interrupted = True
            self.log.warning("Download interrupted by user.")
        except DownloadLimitReached as e:
            self.log.info(str(e))
        except DownloadStopped as e:
            self.log.error(str(e))
            self.log.debug(traceback.format_exc())

        # Checked first, since the statistics are logged as an error if there are any
        success = not interrupted and self.log.counting_handler.error_count == 0
        print_stats(Counter(self.results.values()))

        return success
