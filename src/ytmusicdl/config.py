import json
import re
import tomllib
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from types import NoneType, UnionType
from typing import Any, Literal, get_args, get_origin

from ytmusicdl.types import (
    ArtistRelease,
    AudioFormat,
    AudioQuality,
    CoverFormat,
    LibraryOrder,
)

# Tags that can be set to a fixed value with the metadata option
METADATA_KEYS = {"genre", "album", "album_artist"}


def _matches_type(value: Any, expected: Any) -> bool:
    """Check a value against the kinds of types used by the Config fields"""
    origin = get_origin(expected)

    if origin is Literal:
        return value in get_args(expected)
    if origin is UnionType:
        return any(_matches_type(value, arg) for arg in get_args(expected))
    if origin is list:
        [item_type] = get_args(expected)
        return isinstance(value, list) and all(
            _matches_type(item, item_type) for item in value
        )
    if expected is int:
        # bool is a subclass of int
        return isinstance(value, int) and not isinstance(value, bool)

    return isinstance(value, expected)


def _type_name(expected: Any) -> str:
    """Return a readable name for a Config field type"""
    if get_origin(expected) is Literal:
        return "one of " + ", ".join(repr(arg) for arg in get_args(expected))
    if get_origin(expected) is UnionType:
        return " or ".join(_type_name(arg) for arg in get_args(expected))
    if expected is NoneType:
        return "null"
    return expected.__name__ if isinstance(expected, type) else str(expected)


def _toml_value(value: Any) -> str:
    """Format a value as TOML, using inline tables for dictionaries"""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        # JSON strings are valid TOML strings, except that TOML also escapes DEL
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        # TOML has no null value
        items = [
            f"{_toml_key(key)} = {_toml_value(item)}"
            for key, item in value.items()
            if item is not None
        ]
        return "{ " + ", ".join(items) + " }" if items else "{}"

    raise TypeError(f"Can't write {type(value).__name__} value as TOML: {value!r}")


def _toml_key(key: str) -> str:
    """Format a key as TOML, quoted if necessary"""
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _toml_value(key)


@dataclass
class Config:
    """Configuration settings for YTMusicDL."""

    urls: list[str] = field(default_factory=list)

    base_path: str = "."
    format: AudioFormat = "m4a"
    quality: AudioQuality = "medium"

    auth_file: str | None = None
    cookies_file: str | None = None
    cookies_from_browser: str | None = None
    archive_file: str | None = None
    use_auth_for_album_data: bool = True

    output_template: str = "preset:default"
    cover_format: CoverFormat = "jpg"
    cover_size: int = 500
    # Many players only support a single artist value
    metadata_join_artists: bool = True
    # Album artists that mark an album as a compilation, besides "Various Artists"
    compilation_artists: list[str] = field(default_factory=list)
    # Look up genres on iTunes for songs without a genre in the metadata option
    genre_lookup: bool = True
    # Replacements for genres from iTunes, by their original name
    genre_map: dict = field(default_factory=dict)
    # Look up release dates, disc numbers and missing albums on iTunes
    itunes_lookup: bool = True
    write_playlist_file: bool = True
    skip_existing: bool = True
    skip_download: bool = False
    # Number of new songs to download in a run, 0 for no limit
    download_limit: int = 0
    playlist_limit: int = 5000
    verbose: bool = False
    emojis: bool = True
    log: str | None = None
    log_verbose: bool = True
    cooldown_duration: int = 0

    song_full_metadata: bool = True

    # Releases to get when downloading an artist, "singles" includes EPs
    artist_releases: list[ArtistRelease] = field(
        default_factory=lambda: ["albums", "singles"]
    )

    album_song_instead_of_video: bool = True
    artist_separator: str = "; "
    filename_sanitize_placeholder: str = "_"
    # Simplify file names for Windows, see filenames.py
    windows_filenames: bool = False

    library_order: LibraryOrder = "recently_added"
    library_songs_limit: int = 5000

    supress_ytdlp_output: bool = True
    hide_archive_message: bool = False
    date_format: str = "%d-%m-%Y"
    time_format: str = "%H-%M-%S"
    datetime_format: str = "%d-%m-%Y %H-%M-%S"
    unknown_placeholder: str = "Unknown"
    playlist_extension: Literal["m3u", "m3u8"] = "m3u"

    print_config: bool = False
    ytdlp_config: dict = field(default_factory=dict)

    # Fixed tag values, see METADATA_KEYS
    metadata: dict = field(default_factory=dict)
    # Downloads with their own options, see downloads.py
    downloads: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        """Return the configuration as a dictionary."""
        return asdict(self)

    def as_toml(self) -> str:
        """Return the configuration as the contents of a TOML config file."""
        lines = []
        for key, value in self.as_dict().items():
            if key == "print_config":
                # Only makes sense on the command line
                continue
            if key == "downloads":
                # Tables must come after all other options
                continue
            if value is None:
                lines.append(f"# {key} is not set")
            else:
                lines.append(f"{key} = {_toml_value(value)}")

        for download in self.downloads:
            lines += ["", "[[downloads]]"]
            lines += [
                f"{_toml_key(key)} = {_toml_value(value)}"
                for key, value in download.items()
                if value is not None
            ]

        return "\n".join(lines) + "\n"

    def update(self, **options) -> None:
        """Update options with new values. URLs and downloads are added to the existing ones."""
        unknown = options.keys() - {f.name for f in fields(self)}
        if unknown:
            raise ValueError(
                f"Unknown configuration options: {', '.join(sorted(unknown))}"
            )

        for key, value in options.items():
            if key in ("urls", "downloads") and isinstance(value, list):
                value = getattr(self, key) + value
            setattr(self, key, value)

    def update_from_file(self, config_file: str | Path) -> None:
        """Update options from a TOML or JSON file, depending on its extension.
        Nothing is changed if the file is invalid."""
        config_file = Path(config_file)

        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file {config_file} does not exist.")

        # Some Windows editors add a byte order mark, which utf-8-sig skips
        content = config_file.read_text(encoding="utf-8-sig")

        if config_file.suffix == ".toml":
            try:
                options = tomllib.loads(content)
            except tomllib.TOMLDecodeError as e:
                raise ValueError(f"Invalid TOML format in {config_file}:\n{e}") from None
        else:
            try:
                options = json.loads(content)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON format in {config_file}:\n{e}") from None

        if not isinstance(options, dict):
            raise ValueError(f"{config_file} must contain a JSON object.")

        try:
            updated = replace(self)
            updated.update(**options)
            updated.validate()
        except ValueError as e:
            raise ValueError(f"Invalid configuration options in {config_file}:\n{e}") from None

        self.update(**options)

    def validate(self) -> None:
        """Validate the configuration settings."""

        for f in fields(self):
            value = getattr(self, f.name)
            if not _matches_type(value, f.type):
                raise ValueError(
                    f"Invalid value for '{f.name}': {value!r}, expected {_type_name(f.type)}."
                )

        for key, value in self.metadata.items():
            if key not in METADATA_KEYS:
                raise ValueError(
                    f"Unknown metadata '{key}', expected one of: {', '.join(sorted(METADATA_KEYS))}."
                )
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Metadata '{key}' must be a non-empty string.")

        for genre, replacement in self.genre_map.items():
            if not isinstance(replacement, str) or not replacement.strip():
                raise ValueError(
                    f"'genre_map' value for '{genre}' must be a non-empty string."
                )

        if not self.artist_releases:
            raise ValueError("'artist_releases' must not be empty.")

        if self.archive_file and not self.archive_file.endswith(".json"):
            raise ValueError("Archive file must be a JSON file.")

        if self.auth_file and not self.auth_file.endswith(".json"):
            raise ValueError("Auth file must be a JSON file.")

        if self.quality == "high" and not (
            self.cookies_file or self.cookies_from_browser
        ):
            raise ValueError(
                """High quality formats require authentication for yt-dlp. \
Use --cookies-file or --cookies-from-browser options. \
Refer to yt-dlp documentation for more info."""
            )

        if self.download_limit < 0:
            raise ValueError("Download limit must be 0 or higher.")

        if self.playlist_limit < 1:
            raise ValueError("Playlist limit must be 1 or higher.")

        if self.cover_size < 50:
            raise ValueError("Cover size must be a positive integer >= 50.")
