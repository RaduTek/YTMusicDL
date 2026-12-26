from pathlib import Path
from typing import cast

from ytmusicdl.archive import ArchivePlayListExtended, ArchiveSong


def write_playlist_file(
    base_path: Path, playlist: ArchivePlayListExtended, unicode: bool = True
) -> bool:
    """Write the playlist to a file in M3U format, unless it's already up to date.
    Returns whether the file was written."""

    file_enc = "utf-8" if unicode else "ascii"
    file = base_path / playlist["file"]

    content = "#EXTM3U\n"
    for song in playlist["songs_data"]:
        song = cast(ArchiveSong, song)

        content += f"#EXTINF:{song['duration']},{song["title"]}\n"
        content += f"{song["file"]}\n"

    try:
        if file.read_text(encoding=file_enc) == content:
            return False
    except (FileNotFoundError, UnicodeDecodeError):
        # Not written yet, or not by this program
        pass

    file.write_text(content, encoding=file_enc)
    return True
