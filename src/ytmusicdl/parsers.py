import random
import re
from typing import cast

import ytmusicdl.url as url
import ytmusicdl.utils as utils
from ytmusicdl.config import Config
from ytmusicdl.logger import get_logger
from ytmusicdl.types import (
    VARIOUS_ARTISTS,
    Album,
    AlbumList,
    Artist,
    PlayList,
    Song,
    SongList,
    song_types,
)


class Parser:
    """Base class for parsers"""

    log = get_logger()
    config: Config
    random = random.Random()

    def __init__(self, config: Config):
        self.config = config

    def _get_random_id(self) -> str:
        """Generate a random ID for temporary objects"""
        return "".join(
            self.random.choices(
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=12
            )
        )

    def _get_unknown_id(self) -> str:
        """Generate an ID for unknown objects"""
        return "unknown_" + self._get_random_id()

    def is_compilation(self, artists: list[Artist]) -> bool:
        """Check if any of the album artists mark the album as a compilation"""
        names = [VARIOUS_ARTISTS["name"], *self.config.compilation_artists]
        names = {name.strip().casefold() for name in names}
        return any(a["name"].strip().casefold() in names for a in artists)

    def parse_artist(self, data: dict) -> Artist:
        """Parse an artist from a YouTube Music track response"""
        return Artist(name=data["name"], id=data["id"])

    def parse_artists(self, data: list[dict]) -> list[Artist]:
        """Parse a list of artists from a YouTube Music track response"""
        # Assume an empty artists list means a compilation album, have spotted this for a few compilation albums
        return (
            [self.parse_artist(artist) for artist in data]
            if data
            else [VARIOUS_ARTISTS]
        )

    def parse_wp_track_album(self, data: dict) -> Album:
        """Parse an album from a YouTube Music watch playlist track response"""
        album = Album()

        album["id"] = data["id"]
        album["title"] = data["name"]

        return album

    def parse_cover_art(self, data: list) -> str:
        """Parse the cover art URL from a YouTube Music track response"""

        # Shortcuts to handle common cover URL formats
        last_cover_url = data[-1]["url"]

        # Check if last_url ends with '=s' followed by digits (e.g., '=s196')
        if re.search(r"=s\d+$", last_cover_url):
            last_cover_url = re.sub(r"=s\d+$", "=s", last_cover_url)
            return last_cover_url + str(self.config.cover_size)

        # Check if last_url ends with '=w*-h*-*' (e.g., '=w60-h60-l90-rj')
        if re.search(r"=w\d+-h\d+-.*$", last_cover_url):
            last_cover_url = re.sub(r"=w\d+-h\d+-.*$", "=s", last_cover_url)
            return last_cover_url + str(self.config.cover_size)

        # Sort covers by width and return the largest one that fits the cover size
        all_covers = data.copy()
        all_covers.sort(key=lambda x: x["width"], reverse=True)

        for cover in all_covers:
            if cover["width"] <= self.config.cover_size:
                return cover["url"]

        return all_covers[0]["url"]

    def parse_track_song(self, data: dict) -> Song:
        """Parse a song from a YouTube Music response"""
        song = Song()

        song["id"] = data.get("videoId") or ""
        song["title"] = data.get("title", "Unknown Title")

        if not song["id"]:
            # If videoId is not available, generate a random ID
            # This is required to not break the PlayList or AlbumList dictionary
            song["id"] = self._get_unknown_id()
            song["type"] = "unavailable"
            return song

        if "videoType" in data and data["videoType"] in song_types:
            song["type"] = song_types[data["videoType"]]
        else:
            song["type"] = "unavailable"

        if "thumbnail" in data and type(data["thumbnail"]) is list:
            # Response from watch playlist
            song["cover"] = self.parse_cover_art(data["thumbnail"])
        elif "thumbnails" in data and type(data["thumbnails"]) is list:
            song["cover"] = self.parse_cover_art(data["thumbnails"])

        if "duration_seconds" in data:
            # Available in album tracks
            song["duration"] = data["duration_seconds"]
        elif "duration" in data:
            # Available in album tracks
            song["duration"] = utils.length_to_seconds(data["duration"])
        elif "length" in data:
            # Available in watch playlist
            song["duration"] = utils.length_to_seconds(data["length"])

        if "trackNumber" in data:
            # Available in album tracks
            song["index"] = data["trackNumber"]

        if "isExplicit" in data:
            # Available in album and playlist tracks
            song["explicit"] = data["isExplicit"]

        if "year" in data:
            # Available in watch playlist
            song["year"] = data["year"]

        if "album" in data and isinstance(data["album"], dict):
            # Available in watch playlist
            # On album tracks, it is a string, we ignore it
            song["album"] = self.parse_wp_track_album(data["album"])

        if "artists" in data:
            # Available in watch playlist and album tracks
            song["artists"] = self.parse_artists(data["artists"])

        return song

    def parse_album_data(self, data: dict, id: str) -> Album:
        """Parse album data from a YouTube Music album response"""
        album = Album()

        album["id"] = id
        album["playlist_id"] = data["audioPlaylistId"]
        album["title"] = data["title"]
        album["type"] = data["type"]
        album["year"] = data["year"]
        album["duration"] = data["duration_seconds"]
        album["total"] = data["trackCount"]
        album["artists"] = self.parse_artists(data["artists"])
        album["cover"] = self.parse_cover_art(data["thumbnails"])
        album["compilation"] = self.is_compilation(album["artists"])

        return album

    def parse_album_data_list(self, data: dict, id: str) -> AlbumList:
        """Parse album data from a YouTube Music album list response"""
        album = self.parse_album_data(data, id)

        album_list = AlbumList(**album)
        album_list["songs"] = SongList()

        # Parse song list and add track indexes
        if "tracks" in data:
            for song_data in data["tracks"]:
                try:
                    song = self.parse_track_song(song_data)
                    song["source"] = url.get_source(song["id"])
                    song["metadataFull"] = True
                    album_list["songs"][song["id"]] = song
                except Exception as e:
                    song_txt = "unknown song"
                    if "title" in song_data:
                        song_txt = f"'{song_data["title"]}'"
                    if "videoId" in song_data:
                        song_txt += f" ({song_data['videoId']})"
                    self.log.warning(f"Failed to parse song data for {song_txt}: {e}")
        else:
            raise ValueError("No tracks found in album data.")

        return album_list

    def find_song_in_albumlist(self, song: Song, album: AlbumList | None = None) -> int:
        """Search for a song in album list to find it's index, and update ID in album if necessary"""

        if not album:
            album = cast(AlbumList, song["album"])

        for id, s in album["songs"].items():
            if song["title"].lower() == s["title"].lower():
                # we found song in the album list
                # update album list to replace video with audio song

                old_song = album["songs"].pop(id)
                old_song["id"] = song["id"]
                old_song["type"] = song["type"]
                old_song["duration"] = song["duration"]
                album["songs"][song["id"]] = old_song

                song["index"] = old_song["index"]
                if "explicit" in old_song:
                    song["explicit"] = old_song["explicit"]

                return old_song["index"]

        raise KeyError("Song not found in album!")

    def parse_playlist_data(self, data: dict) -> PlayList:
        """Parse playlist data from a YouTube Music playlist response"""
        playlist = PlayList()

        playlist["id"] = data["id"]
        playlist["title"] = data["title"]
        playlist["duration"] = data["duration_seconds"]
        playlist["total"] = data["trackCount"]
        playlist["cover"] = self.parse_cover_art(data["thumbnails"])
        if data.get("author"):
            playlist["authors"] = [self.parse_artist(data["author"])]
        if data.get("privacy"):
            playlist["visibility"] = data["privacy"].capitalize()
        playlist["songs"] = SongList()

        # Parse song list
        if "tracks" in data:
            for song_data in data["tracks"]:
                try:
                    song = self.parse_track_song(song_data)
                    song["source"] = url.get_source(song["id"])
                    playlist["songs"][song["id"]] = song
                except Exception as e:
                    song_txt = "unknown song"
                    if "title" in song_data:
                        song_txt = f"'{song_data["title"]}'"
                    if "videoId" in song_data:
                        song_txt += f" ({song_data['videoId']})"
                    self.log.warning(f"Failed to parse song data for {song_txt}: {e}")
        else:
            raise ValueError("No tracks found in album data.")

        return playlist
