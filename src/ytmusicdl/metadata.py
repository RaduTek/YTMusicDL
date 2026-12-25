from ytmusicdl.types import Artist, Song
from ytmusicdl.config import Config
import base64

from mutagen.flac import Picture
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus


def __merge_artists(artists: list[Artist]) -> str:
    """Merge artist names into a single string."""
    if len(artists) == 1:
        return artists[0]["name"]

    # Join artists with commas, except the last one which is joined by '&'
    return ", ".join(artist["name"] for artist in artists[:-1]) + " & " + artists[-1]["name"]


def __optionally_merge_artists(artists: list[Artist], config: Config) -> list[str]:
    """Merge artist names into a single string based on config."""
    if config.metadata_join_artists:
        return [__merge_artists(artists)]
    else:
        return [artist["name"] for artist in artists]


def __embed_aac(file: str, song: Song, config: Config):
    imageformat = (
        MP4Cover.FORMAT_PNG if config.cover_format == "png" else MP4Cover.FORMAT_JPEG
    )

    audio = MP4(file)

    audio["\xa9nam"] = song["title"]

    if "artists" in song:
        audio["\xa9ART"] = __optionally_merge_artists(song["artists"], config)

    if "year" in song:
        audio["\xa9day"] = str(song["year"])

    if "index" in song:
        audio["trkn"] = [(song["index"], 1)]

    if "album" in song:
        album = song["album"]
        audio["\xa9alb"] = album["title"]

        if "year" in album:
            audio["\xa9day"] = str(album["year"])
        if "artists" in album:
            audio["aART"] = [artist["name"] for artist in album["artists"]]
        if "total" in album and "index" in song:
            audio["trkn"] = [(song["index"], album["total"])]

        if "cover_data" in album:
            audio["covr"] = [MP4Cover(album["cover_data"], imageformat=imageformat)]

    if "cover_data" in song:
        audio["covr"] = [MP4Cover(song["cover_data"], imageformat=imageformat)]

    audio.save()


def __embed_opus(file: str, song: Song, config: Config):
    audio = OggOpus(file)

    audio["title"] = song["title"]

    if "artists" in song:
        audio["artist"] = __optionally_merge_artists(song["artists"], config)

    if "year" in song:
        audio["date"] = str(song["year"])

    if "index" in song:
        audio["tracknumber"] = str(song["index"])

    if "album" in song:
        album = song["album"]
        audio["album"] = album["title"]

        if "year" in album:
            audio["date"] = str(album["year"])
        if "artists" in album:
            audio["albumartist"] = [artist["name"] for artist in album["artists"]]
        if "total" in album and "index" in song:
            audio["tracknumber"] = f"{song['index']}/{album['total']}"

    if "cover_data" in song:
        pic = Picture()
        pic.data = song["cover_data"]
        pic.type = 3  # Cover (front)
        pic.desc = "Cover"
        pic.mime = "image/png" if config.cover_format == "png" else "image/jpeg"

        print(f"Embedding cover art of size {len(song['cover_data'])} bytes as {pic.mime}")

        encoded = base64.b64encode(pic.write()).decode("ascii")
        audio["metadata_block_picture"] = [encoded]

    audio.save()


def embed_metadata(file: str, song: Song, config: Config):
    if config.format == "m4a":
        __embed_aac(file, song, config)
    elif config.format == "opus":
        __embed_opus(file, song, config)
    else:
        raise ValueError("Invalid audio format specified in config")
