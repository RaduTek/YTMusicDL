from io import BytesIO
from pathlib import Path
from typing import Any, cast

import requests
from PIL import Image
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

import ytmusicdl.url as url
import ytmusicdl.utils as utils
from ytmusicdl.config import Config
from ytmusicdl.logger import get_logger
from ytmusicdl.types import AudioFormat, AudioQuality, Song, Sourceable

ytdlp_format_map: dict[AudioFormat, dict[AudioQuality, str]] = {
    "opus": {
        "medium": "251",
        "high": "774/251",
    },
    "m4a": {
        "medium": "140",
        "high": "141/140",
    },
}


class DownloadStopped(Exception):
    """Raised when no more songs can be downloaded, so the rest must not be tried"""


class SignInRequired(DownloadStopped):
    """Raised when YouTube blocks downloads until the user signs in"""


class Downloader:
    """Downloader class to handle audio downloads and cover art retrieval"""

    config: Config
    log = get_logger()

    def __init__(self, config: Config):
        self.config = config

    def generate_ytdlp_opts(self, output_path: str) -> dict:
        """Generate options for youtube-dl"""

        silent = self.config.supress_ytdlp_output and not self.config.verbose

        ytdlp_opts = {
            "format": ytdlp_format_map[self.config.format][self.config.quality],
            "extractaudio": True,
            "quiet": silent,
            "no_warnings": silent,
            "noprogress": silent,
            "outtmpl": output_path,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": self.config.format,
                }
            ],
        }

        if self.config.cookies_from_browser is not None:
            ytdlp_opts["cookiesfrombrowser"] = (self.config.cookies_from_browser,)

        if self.config.cookies_file is not None:
            ytdlp_opts["cookiefile"] = self.config.cookies_file

        if self.config.ytdlp_config:
            # Load additional yt-dlp options from config
            # Merge with existing postprocessors if any
            postprocessors = ytdlp_opts.get("postprocessors", [])
            postprocessors += self.config.ytdlp_config.get("postprocessors", [])

            ytdlp_opts.update(self.config.ytdlp_config)

            ytdlp_opts["postprocessors"] = postprocessors

        self.log.debug(f"Generated ytdlp_opts: {ytdlp_opts}")

        return ytdlp_opts

    def download_audio(self, song: Song, output_path: str):
        """Download audio from a song to the output path"""

        self.log.debug(f"Downloading {song['title']} to {output_path}")

        format = self.config.format
        # The path is given without an extension, so that yt-dlp always converts the
        # container. Otherwise M4A files would be marked as MP4 instead. The '.temp' is
        # needed for names that already end with something like an extension.
        temp_path = output_path.removesuffix(f".{format}") + ".temp"

        # Sequences that start with '%' would be replaced
        ytdlp_opts = self.generate_ytdlp_opts(temp_path.replace("%", "%%"))

        with YoutubeDL(cast(Any, ytdlp_opts)) as ytdlp:
            try:
                status = ytdlp.download([song["source"]["url"]])
            except DownloadError as e:
                # Not the same as 'Sign in to confirm your age', which is for one song
                if "not a bot" in str(e):
                    raise SignInRequired(
                        f"Stopped at {utils.sourceable_str(song)}, because YouTube is "
                        "blocking downloads until you sign in.\n"
                        "Use --cookies-from-browser or --cookies, or try again later."
                    ) from e
                raise
            if status != 0:
                self.log.error(f"Failed to download {song['title']}")
                raise Exception(f"Failed to download {song['title']}")

        Path(f"{temp_path}.{format}").replace(output_path)
        self.log.debug(f"Downloaded {song['title']}")

    def download_cover(self, sourceable: Sourceable):
        """Download cover for a sourceable object"""

        if "cover" not in sourceable:
            raise RuntimeError("Sourceable object does not have a cover art URL")

        if "cover_data" in sourceable:
            self.log.debug(
                f"Cover already downloaded for {utils.sourceable_str(sourceable)}"
            )
            return

        cover_format = self.config.cover_format
        self.log.debug(
            f"Downloading cover for {utils.sourceable_str(sourceable)} in format {cover_format}"
        )

        cover_url = sourceable["cover"]
        cover_data = requests.get(cover_url).content

        if cover_format not in ["png", "jpg"]:
            raise ValueError("Invalid cover format specified in config")

        if cover_format == "jpg":
            cover_format = "jpeg"

        image = Image.open(BytesIO(cover_data))
        output = BytesIO()

        if image.mode == "RGBA" and cover_format == "jpeg":
            image = image.convert("RGB")

        image.save(output, format=cover_format)
        cover_data = output.getvalue()

        self.log.debug(f"Downloaded cover for '{sourceable['title']}'")

        sourceable["cover_data"] = cover_data

    def get_playlist_items(self, playlist_url: str) -> list[Sourceable]:
        ytdlp_opts = {
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "extract_flat": True,
            "skip_download": True,
        }

        with YoutubeDL(cast(Any, ytdlp_opts)) as ydl:
            info = cast(dict | None, ydl.extract_info(playlist_url, download=False))
            if isinstance(info, dict) and "entries" in info:
                entries = info["entries"]
                videos = []

                for entry in entries:
                    if "id" in entry and "title" in entry:
                        videos.append(
                            Sourceable(
                                id=entry["id"],
                                title=entry["title"],
                                source=url.get_source(entry["id"]),
                            )
                        )

                return videos
            else:
                return []
