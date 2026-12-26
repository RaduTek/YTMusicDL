from typing import Literal, TypedDict, get_args

AudioFormat = Literal["opus", "m4a"]
audio_formats = list(get_args(AudioFormat))

AudioQuality = Literal["medium", "high"]
audio_qualities = list(get_args(AudioQuality))

ArtistRelease = Literal["albums", "singles"]
artist_releases = list(get_args(ArtistRelease))

CoverFormat = Literal["png", "jpg"]
cover_formats = list(get_args(CoverFormat))

LibraryOrder = Literal["a_to_z", "z_to_a", "recently_added"]

SongType = Literal["audio", "video", "unavailable"]

# "simulated" is used for the skip_download option
SongResult = Literal["downloaded", "simulated", "existing", "unavailable"]

UrlType = Literal[
    "watch", "playlist", "album", "artist", "liked_songs", "library_songs"
]

song_types: dict[str, SongType] = {
    "MUSIC_VIDEO_TYPE_ATV": "audio",
    "MUSIC_VIDEO_TYPE_OMV": "video",
    "MUSIC_VIDEO_TYPE_UGC": "video",
    "MUSIC_VIDEO_TYPE_OFFICIAL_SOURCE_MUSIC": "video",
}


class Source(TypedDict, total=False):
    url: str
    type: UrlType
    subtype: UrlType
    id: str


def is_source(obj: object) -> bool:
    """Check if an object is a valid source."""
    return isinstance(obj, dict) and "url" in obj and "type" in obj and "id" in obj


class Sourceable(TypedDict, total=False):
    id: str
    title: str
    source: Source
    cover: str
    cover_data: bytes


def is_sourceable(obj: object) -> bool:
    """Check if an object is sourceable."""
    return isinstance(obj, dict) and "id" in obj and "title" in obj and "source" in obj


class Artist(TypedDict):
    name: str
    id: str


ArtistList = dict[str, Artist]

VARIOUS_ARTISTS: Artist = {"id": "VARIOUS", "name": "Various Artists"}


class Album(Sourceable, total=False):
    playlist_id: str
    type: str
    year: int
    duration: int
    total: int
    artists: list[Artist]
    compilation: bool


class Song(Sourceable, total=False):
    duration: int
    year: int
    type: SongType
    artists: list[Artist]
    genre: str
    release_date: str
    disc: int
    disc_total: int
    lyrics: str
    lyrics_source: str
    index: int
    explicit: bool
    album: Album
    playlist: "PlayList"
    playlist_index: int
    metadataFull: bool


SongList = dict[str, Song]


class AlbumList(Album, total=False):
    songs: SongList


class PlayList(Sourceable, total=False):
    authors: list[Artist]
    year: int
    duration: int
    total: int
    visibility: str
    description: str
    songs: SongList
