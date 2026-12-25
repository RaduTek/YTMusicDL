from dataclasses import dataclass, asdict, field, replace
import json
from pathlib import Path
from ytmusicdl.types import AudioFormat, AudioQuality, CoverFormat
from typing import Literal


@dataclass
class Config():
    """Configuration settings for YTMusicDL."""

    urls: list[str] = field(default_factory=list)

    base_path: str = "."
    format: AudioFormat = "m4a"
    quality: AudioQuality = "medium"

    auth_file: str | None = None
    cookies_file: str | None = None
    archive_file: str | None = None
    use_auth_for_album_data: bool = False

    output_template: str = "preset:default"
    cover_format: CoverFormat = "jpg"
    cover_size: int = 500
    metadata_join_artists: bool = True
    write_cover: bool = False
    write_lyrics: bool = False
    write_playlist_file: bool = True
    no_lyrics: bool = False
    skip_existing: bool = True
    skip_download: bool = False
    download_limit: int = 0
    playlist_limit: int = 5000
    verbose: bool = False
    emojis: bool = True
    log: str | None = None
    log_verbose: bool = False
    failed_download_threshold: int = 0
    cooldown_duration: int = 0

    song_full_metadata: bool = True

    album_song_instead_of_video: bool = True
    artist_separator: str = "; "
    filename_separator: str = ", "
    filename_sanitize_placeholder: str = "_"

    library_limit: int = 250
    library_order: str = "recently_added"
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


    def as_dict(self) -> dict:
        """Return the configuration as a dictionary."""
        return asdict(self)


    def validate(self):
        """Validate the configuration settings."""

        if self.archive_file and not self.archive_file.endswith(".json"):
            raise ValueError("Archive file must be a JSON file.")
        if self.auth_file and not self.auth_file.endswith(".json"):
            raise ValueError("Auth file must be a JSON file.")

        if self.quality == "high" and not self.cookies_file:
            raise ValueError(
                """High quality formats require authentication for yt-dlp. \
    Use --cookies-file option to specify a cookies file. \
    Refer to yt-dlp documentation for more info."""
            )

        if self.cover_size < 50:
            raise ValueError("Cover size must be a positive integer >= 50.")
        

    def update(self, **kwargs):
        """Update the configuration settings with new values."""
        existing_urls = self.urls
        new_urls = kwargs.get("urls", [])

        kwargs["urls"] = existing_urls + new_urls

        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
            else:
                raise ValueError(f"Invalid configuration option: {key}")


    def changed(self) -> dict:
        """Return a dictionary of configuration options that differ from the default."""
#type: ignore
        config_dict = asdict(self)
        defaults_dict = asdict(Config())
        return {
            k: v
            for k, v in config_dict.items()
            if k not in defaults_dict or (k in defaults_dict and v != defaults_dict[k])
        }


    @staticmethod
    def __load_and_validate_file(config_file: str | Path) -> dict:
        """Load and validate a configuration file."""

        config_file = Path(config_file)

        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file {config_file} does not exist.")
        with open(config_file, "r", encoding="utf-8") as f:
            try:
                imported_config: dict[str, object] = json.load(f)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON format in {config_file}:\n{e}")

        if not isinstance(imported_config, dict):
            raise ValueError(f"Configuration file {config_file} must contain a JSON object (dictionary).")

        return imported_config


    @staticmethod
    def import_config(config_file: str | Path) -> "Config":
        """Import configuration from a JSON file."""

        config_file = Path(config_file)

        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file {config_file} does not exist.")
        with open(config_file, "r", encoding="utf-8") as f:
            try:
                imported_config: dict[str, object] = json.load(f)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON format in {config_file}:\n{e}")

        if not isinstance(imported_config, dict):
            raise ValueError(f"Configuration file {config_file} must contain a JSON object (dictionary).")

        config = Config(**imported_config)  # type: ignore

        try:
            config.validate()
        except ValueError as e:
            raise ValueError(f"Invalid configuration options in {config_file}:\n{e}")

        return config


    def update_from_file(self, config_file: str | Path):
        """Update the configuration settings from a JSON file."""

        imported_config = Config.__load_and_validate_file(config_file)

        updated_config = replace(self, **imported_config)

        try:
            updated_config.validate()
        except ValueError as e:
            raise ValueError(f"Invalid configuration options in {config_file}:\n{e}")

        return updated_config