import argparse
import sys
from pathlib import Path
from typing import NoReturn

from ytmusicdl import YTMusicDL
from ytmusicdl.config import Config
from ytmusicdl.types import audio_formats, audio_qualities, cover_formats


def _format_error(message: str) -> str:
    return f"❌ {message}"


def _print_error(message: str) -> NoReturn:
    """Print an error message to stderr."""
    sys.stderr.write(f"{_format_error(message)}\n")
    sys.exit(1)


def _load_config_file(config: Config, directory: Path):
    """Load the config file in a directory, if there is one. TOML is preferred over JSON."""
    files = [directory / "ytmusicdl.toml", directory / "ytmusicdl.json"]
    files = [file for file in files if file.exists()]

    if len(files) > 1:
        sys.stderr.write(f"⚠️ Ignoring {files[1]}, using {files[0].name} instead\n")
    if files:
        config.update_from_file(files[0])


class CustomHelpFormatter(argparse.HelpFormatter):
    def _split_lines(self, text, width):
        if text.startswith("R|"):
            return text[2:].splitlines()
        return argparse.HelpFormatter._split_lines(self, text, width)


class CustomArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, formatter_class=CustomHelpFormatter, **kwargs)

    def print_usage(self, file=None):
        if file is None:
            file = sys.stderr
        file.write("📖 ")
        super().print_usage(file)

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write(f"\n{_format_error(message)}\n")
        sys.exit(2)


def main():
    config = Config()

    parser = CustomArgumentParser(
        prog="ytmusicdl",
        description="Download music from YouTube Music using YTMusicDL.",
        # Leave out options that were not given, so they don't override config files
        argument_default=argparse.SUPPRESS,
    )
    parser.add_argument(
        "urls", metavar="URL", type=str, nargs="*", help="List of URL(s) to download"
    )
    parser.add_argument(
        "-b",
        "--base-path",
        type=str,
        metavar="PATH",
        help="Base path for downloads (default: current directory)",
    )
    parser.add_argument(
        "-f",
        "--format",
        type=str.lower,
        choices=audio_formats,
        help=f"Audio output format (default: {config.format})",
    )
    parser.add_argument(
        "-q",
        "--quality",
        type=str.lower,
        choices=audio_qualities,
        help=f"Audio quality (default: {config.quality})",
    )
    parser.add_argument(
        "-o",
        "--output-template",
        type=str,
        help="Output file path template (see documentation for format)",
    )
    parser.add_argument(
        "--windows-filenames",
        action=argparse.BooleanOptionalAction,
        help="Simplify file names for Windows, by removing emojis, accents and special characters (default: disabled)",
    )
    parser.add_argument(
        "-a",
        "--archive",
        type=str,
        dest="archive_file",
        metavar="FILE",
        help="Path to the archive file to keep track of downloaded items",
    )
    parser.add_argument(
        "--cover-format",
        type=str.lower,
        choices=cover_formats,
        help=f"Cover image format (default: {config.cover_format})",
    )
    parser.add_argument(
        "--genre",
        type=str,
        help="Genre to set for all songs downloaded from the given URL(s)",
    )
    parser.add_argument(
        "--genre-lookup",
        action=argparse.BooleanOptionalAction,
        help="Look up genres on iTunes when no genre is set (default: enabled)",
    )
    parser.add_argument(
        "--itunes-lookup",
        action=argparse.BooleanOptionalAction,
        help="Look up release dates, disc numbers and missing albums on iTunes (default: enabled)",
    )
    parser.add_argument(
        "--join-artists",
        action=argparse.BooleanOptionalAction,
        dest="metadata_join_artists",
        help="Join multiple artists into a single metadata value, for players that only support one (default: enabled)",
    )
    parser.add_argument(
        "--cover-size",
        type=int,
        metavar="SIZE",
        help=f"Size of the cover image in pixels (default: {config.cover_size})",
    )
    parser.add_argument(
        "--auth-file",
        type=str,
        help="Path to the authentication file (refer to ytmusicapi documentation for generating this file)",
    )
    parser.add_argument(
        "--cookies",
        type=str,
        dest="cookies_file",
        metavar="FILE",
        help="Path to the cookies file (used for yt-dlp audio download - check yt-dlp documentation for more info)",
    )
    parser.add_argument(
        "--cookies-from-browser",
        type=str,
        metavar="BROWSER",
        help="Browser to extract cookies from (used for yt-dlp audio download - check yt-dlp documentation for more info)",
    )
    parser.add_argument(
        "--download-limit",
        type=int,
        metavar="COUNT",
        help="Stop after downloading this many new songs (default: no limit)",
    )
    parser.add_argument(
        "--playlist-limit",
        type=int,
        metavar="COUNT",
        help=f"Only get this many songs from the start of each playlist (default: {config.playlist_limit})",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Skip the actual download, useful for testing or when you only want to generate metadata",
    )
    parser.add_argument(
        "--overwrite-existing",
        action="store_false",
        dest="skip_existing",
        help="Overwrite existing files if they already exist",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose output",
    )
    parser.add_argument(
        "--log",
        type=str,
        dest="log",
        metavar="FILE",
        help="Path to the log file",
    )
    parser.add_argument(
        "--log-verbose",
        action="store_true",
        help="Enable verbose output in the log file",
    )
    parser.add_argument(
        "--hide-archive-message",
        action="store_true",
        help="Hide the 'already exists in archive' message when using the archive file",
    )
    parser.add_argument(
        "--print-config",
        action="store_true",
        help="Print the current configuration in TOML format and exit",
    )

    # Parse command line arguments
    args = vars(parser.parse_args())
    genre = args.pop("genre", None)
    if genre is not None and not args.get("urls"):
        parser.error("--genre requires at least one URL")

    # Load config from global file
    try:
        _load_config_file(config, Path("~/.config").expanduser())
    except Exception as e:
        _print_error(f"Error loading global config:\n{e}")

    # Load config from current working path
    try:
        _load_config_file(config, Path(args.get("base_path", Config.base_path)))
    except Exception as e:
        _print_error(f"Error loading local config:\n{e}")

    # Override with the options given on the command line
    config.update(**args)
    if genre is not None:
        # Also takes priority over the genres of configured downloads
        config.metadata = {**config.metadata, "genre": genre}
        for download in config.downloads:
            if isinstance(download.get("metadata"), dict):
                download["metadata"].pop("genre", None)

    if config.print_config:
        print(config.as_toml(), end="")
        return

    try:
        config.validate()
    except ValueError as e:
        _print_error(f"Configuration error: {e}")

    try:
        ytmusicdl = YTMusicDL(config)
    except Exception as e:
        _print_error(f"Error initializing YTMusicDL: {e}")

    try:
        urls = config.urls
        if not args.get("urls"):
            # No URLs given, get everything defined in the config files
            urls = urls + [download["url"] for download in config.downloads]
        success = ytmusicdl.download_many(list(dict.fromkeys(urls)))
    except Exception as e:
        ytmusicdl.log.error("Error during download: %s", e)
        sys.exit(1)

    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()
