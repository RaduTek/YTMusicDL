import logging
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from typing import Any, cast

from ytmusicdl.config import Config
from ytmusicdl.types import SongResult

STATUS_LEVEL_NUM = 25
SUCCESS_LEVEL_NUM = 35


class CustomLogger(logging.getLoggerClass()):
    STATUS = STATUS_LEVEL_NUM
    SUCCESS = SUCCESS_LEVEL_NUM

    counting_handler: "CountingHandler"

    def status(self, msg: object, *args: object, **kwargs: Any) -> None:
        """
        Log 'msg % args' with severity 'STATUS'.
        """
        if self.isEnabledFor(self.STATUS):
            self._log(self.STATUS, msg, args, **kwargs)

    def success(self, msg: object, *args: object, **kwargs: Any) -> None:
        """
        Log 'msg % args' with severity 'SUCCESS'.
        """
        if self.isEnabledFor(self.SUCCESS):
            self._log(self.SUCCESS, msg, args, **kwargs)


logging.setLoggerClass(CustomLogger)
logging.addLevelName(STATUS_LEVEL_NUM, "STATUS")
logging.addLevelName(SUCCESS_LEVEL_NUM, "SUCCESS")


class CustomStreamHandler(logging.StreamHandler):
    def emit(self, record):
        try:
            msg = self.format(record)
            if record.levelname == "STATUS":
                # End with carriage return and no newline
                if self.level <= logging.DEBUG:
                    # If debug level, overwrite the line
                    msg += "\n"
                self.stream.write("\r\x1b[2K" + msg)
                self.flush()
            else:
                # Default behavior: newline at the end
                self.stream.write("\x1b[2K\r" + msg + "\n")
                self.flush()
        except Exception:
            self.handleError(record)


class EmojiFormatter(logging.Formatter):
    EMOJI_MAP = {
        "DEBUG": "🐛",
        "INFO": "ℹ️",
        "STATUS": "🔄",
        "SUCCESS": "✅",
        "WARNING": "⚠️",
        "ERROR": "❌",
        "CRITICAL": "💥",
    }

    def format(self, record: logging.LogRecord) -> str:
        emoji = self.EMOJI_MAP.get(record.levelname, "")
        # Customize the format here
        formatted_message = super().format(record)
        return f"{emoji} {formatted_message}"


class CountingHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.error_count = 0
        self.warning_count = 0

    def emit(self, record):
        if record.levelno == logging.ERROR:
            self.error_count += 1
        elif record.levelno == logging.WARNING:
            self.warning_count += 1

    def reset_counts(self):
        """Reset the counts for errors and warnings."""
        self.error_count = 0
        self.warning_count = 0


def init_logger(config: Config) -> CustomLogger:
    """Initialize the logger for YTMusicDL."""

    log = cast(CustomLogger, logging.getLogger("YTMusicDL"))
    log.propagate = False
    log.setLevel(
        logging.DEBUG if config.log_verbose or config.verbose else logging.INFO
    )

    # Configure logger to show info messages on stdout
    console_handler = CustomStreamHandler()
    console_handler.setLevel(logging.DEBUG if config.verbose else logging.INFO)
    if config.emojis:
        console_formatter = EmojiFormatter("%(message)s")
    else:
        console_formatter = logging.Formatter("%(levelname)s: %(message)s")
    console_handler.setFormatter(console_formatter)
    log.addHandler(console_handler)

    # Add a counting handler to track errors and warnings
    counting_handler = CountingHandler()
    counting_handler.setLevel(logging.WARNING)
    log.addHandler(counting_handler)
    log.counting_handler = counting_handler

    # Setup logging to file
    if type(config.log) is str:
        log_file = Path(config.base_path) / config.log
        log_level = logging.DEBUG if config.log_verbose else logging.INFO

        log_file.parent.mkdir(parents=True, exist_ok=True)
        log_file_handler = logging.FileHandler(log_file)
        log_file_handler.setLevel(log_level)
        log_file_formatter = logging.Formatter(
            "%(asctime)s: %(levelname)s: %(message)s"
        )
        log_file_handler.setFormatter(log_file_formatter)
        log.addHandler(log_file_handler)

    return log


def get_logger() -> CustomLogger:
    """Get the logger instance for YTMusicDL."""
    return cast(CustomLogger, logging.getLogger("YTMusicDL"))


def _count(count: int, noun: str) -> str:
    return f"{count} {noun}{'s' if count != 1 else ''}"


def print_stats(results: Counter[SongResult]):
    """Print the number of songs by result, and the errors and warnings logged."""

    log = get_logger()
    errors = log.counting_handler.error_count
    warnings = log.counting_handler.warning_count

    if results["simulated"]:
        parts = [f"Checked {_count(results['simulated'], 'song')} without downloading"]
    elif results["downloaded"]:
        parts = [f"Downloaded {_count(results['downloaded'], 'song')}"]
    else:
        parts = ["Nothing new was downloaded"]

    if results["existing"]:
        parts.append(f"{results['existing']} already downloaded")
    if results["unavailable"]:
        parts.append(f"{results['unavailable']} unavailable")
    if errors:
        parts.append(_count(errors, "error"))
    if warnings:
        parts.append(_count(warnings, "warning"))

    message = ", ".join(parts) + "."

    if errors:
        log.error(message)
    elif warnings or not results:
        log.warning(message)
    else:
        log.success(message)


def print_versions():
    """Print the versions of the dependencies."""

    log = get_logger()

    log.info(f"YTMusicDL {version('ytmusicdl')}")
    log.debug(f"Platform: {sys.platform}, Python: {sys.version}")
    log.debug(
        f"Package versions: yt-dlp: {version('yt-dlp')}, ytmusicapi: {version('ytmusicapi')}"
    )
