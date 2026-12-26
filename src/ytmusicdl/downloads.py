from dataclasses import dataclass, fields, replace

import ytmusicdl.url as url
from ytmusicdl.config import Config
from ytmusicdl.presets import fill_presets
from ytmusicdl.template import check_template
from ytmusicdl.types import Source

# Options that apply to the whole run, so they can't be set for a single download
GLOBAL_OPTIONS = {
    *("urls", "downloads", "print_config"),
    *("base_path", "archive_file", "hide_archive_message"),
    *("auth_file", "cookies_file", "cookies_from_browser"),
    "download_limit",
    *("verbose", "emojis", "log", "log_verbose"),
}

DOWNLOAD_OPTIONS = {f.name for f in fields(Config)} - GLOBAL_OPTIONS


@dataclass
class Download:
    """A download with its own configuration"""

    source: Source
    config: Config
    # Used for the playlist file instead of the playlist's title
    name: str | None = None


def _parse_download(entry: dict, config: Config) -> Download:
    options = dict(entry)
    entry_url = options.pop("url", None)

    if not isinstance(entry_url, str) or not entry_url:
        raise ValueError("Missing 'url'.")

    try:
        source = url.get_source(entry_url)
    except KeyError as e:
        raise ValueError(f"Missing {e} parameter in URL.") from None

    name = options.pop("name", None)
    if name is not None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("'name' must be a non-empty string.")
        # Albums can also have playlist URLs, but don't get a playlist file
        is_playlist = source["type"] == "playlist" and source.get("subtype") != "album"
        if not is_playlist and source["type"] != "library_songs":
            raise ValueError("'name' can only be set for playlists.")

    for key in options:
        if key in GLOBAL_OPTIONS:
            raise ValueError(f"'{key}' can't be set for a single download.")
        if key not in DOWNLOAD_OPTIONS:
            raise ValueError(f"Unknown option '{key}'.")

    # These are added to the ones that apply to all downloads
    for key in ("metadata", "genre_map"):
        if isinstance(options.get(key), dict):
            options[key] = {**getattr(config, key), **options[key]}

    download_config = replace(config, urls=[], downloads=[], **options)
    download_config.validate()
    fill_presets(download_config)
    check_template(download_config.output_template)

    return Download(source, download_config, name)


def parse_downloads(config: Config) -> dict[str, Download]:
    """Parse the downloads defined in the configuration, by source ID.
    If a source is defined more than once, the last definition is used."""
    downloads = {}

    for number, entry in enumerate(config.downloads, start=1):
        try:
            download = _parse_download(entry, config)
        except ValueError as e:
            name = entry.get("url", "no URL")
            raise ValueError(f"Invalid download #{number} ({name}): {e}") from None

        downloads[download.source["id"]] = download

    return downloads
