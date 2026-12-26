import base64
from io import BytesIO

from mutagen.flac import Picture
from mutagen.id3 import PictureType
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from PIL import Image

from ytmusicdl.config import Config
from ytmusicdl.types import Artist, Song

# Value of the iTunes content advisory tag for explicit tracks
ITUNES_EXPLICIT = 1


def __artist_names(artists: list[Artist], config: Config) -> list[str]:
    """Get artist names as tag values, joined into a single value if configured"""
    names = [artist["name"] for artist in artists]

    if config.metadata_join_artists and len(names) > 1:
        return [", ".join(names[:-1]) + " & " + names[-1]]

    return names


def __embed_aac(file: str, song: Song, config: Config):
    imageformat = (
        MP4Cover.FORMAT_PNG if config.cover_format == "png" else MP4Cover.FORMAT_JPEG
    )

    audio = MP4(file)

    audio["\xa9nam"] = song["title"]

    if "artists" in song:
        audio["\xa9ART"] = __artist_names(song["artists"], config)

    if "year" in song:
        audio["\xa9day"] = str(song["year"])

    if "index" in song:
        audio["trkn"] = [(song["index"], 1)]

    if "disc" in song:
        audio["disk"] = [(song["disc"], song["disc_total"])]

    if song.get("genre"):
        audio["\xa9gen"] = song["genre"]

    if song.get("explicit"):
        audio["rtng"] = [ITUNES_EXPLICIT]

    if "album" in song:
        album = song["album"]
        audio["\xa9alb"] = album["title"]

        if "year" in album:
            audio["\xa9day"] = str(album["year"])
        if "artists" in album:
            audio["aART"] = __artist_names(album["artists"], config)
        if "total" in album and "index" in song:
            audio["trkn"] = [(song["index"], album["total"])]
        if album.get("compilation"):
            audio["cpil"] = True

        if "cover_data" in album:
            audio["covr"] = [MP4Cover(album["cover_data"], imageformat=imageformat)]

    if "cover_data" in song:
        audio["covr"] = [MP4Cover(song["cover_data"], imageformat=imageformat)]

    if "release_date" in song:
        # There is only one date tag, which can have a year or a full date
        audio["\xa9day"] = song["release_date"]

    audio.save()


def __opus_picture(cover_data: bytes) -> str:
    """Encode cover art as a base64 FLAC picture block, as used by Vorbis comments"""
    picture = Picture()
    picture.type = PictureType.COVER_FRONT
    picture.data = cover_data

    with Image.open(BytesIO(cover_data)) as image:
        picture.mime = image.get_format_mimetype()
        picture.width, picture.height = image.size
        picture.depth = len(image.getbands()) * 8

    return base64.b64encode(picture.write()).decode("ascii")


def __embed_opus(file: str, song: Song, config: Config):
    audio = OggOpus(file)
    album = song.get("album", {})

    audio["title"] = song["title"]

    if "artists" in song:
        audio["artist"] = __artist_names(song["artists"], config)

    if song.get("genre"):
        audio["genre"] = song["genre"]

    # Album year takes priority over the song year
    date = song.get("release_date") or album.get("year") or song.get("year")
    if date:
        audio["date"] = str(date)

    if song.get("index") is not None:
        audio["tracknumber"] = str(song["index"])

    if "disc" in song:
        audio["discnumber"] = str(song["disc"])
        audio["disctotal"] = str(song["disc_total"])

    if "title" in album:
        audio["album"] = album["title"]
    if "artists" in album:
        audio["albumartist"] = __artist_names(album["artists"], config)
    if album.get("total"):
        audio["tracktotal"] = str(album["total"])

    # Song cover takes priority over the album cover
    cover_data = song.get("cover_data") or album.get("cover_data")
    if cover_data:
        audio["metadata_block_picture"] = __opus_picture(cover_data)

    audio.save()


def embed_metadata(file: str, song: Song, config: Config):
    if config.format == "m4a":
        __embed_aac(file, song, config)
    elif config.format == "opus":
        __embed_opus(file, song, config)
    else:
        raise ValueError("Invalid audio format specified in config")
