import re
from datetime import datetime
from difflib import get_close_matches

from ytmusicdl.config import Config
from ytmusicdl.filenames import simplify_path, simplify_value
from ytmusicdl.types import Song

# Keys that can be used in templates, not all are available for every song
TEMPLATE_KEYS = {
    "ext",
    *("date", "time", "date_time", "datetime"),
    *(
        f"song_{key}"
        for key in (
            *("id", "title", "artist", "artists", "duration", "year", "type"),
            *("index", "playlist_index"),
        )
    ),
    *(
        f"album_{key}"
        for key in (
            *("id", "title", "artist", "artists", "duration", "year", "type"),
            *("total", "playlist_id"),
        )
    ),
    *(
        f"playlist_{key}"
        for key in (
            *("id", "title", "author", "authors", "duration", "total"),
            "visibility",
        )
    ),
}


def sanitize_value(value: str, config: Config) -> str:
    """Sanitize a value to be used in a filename"""
    if config.windows_filenames:
        # Nothing is left of some values, like titles with only emojis or dots
        return simplify_value(value) or config.unknown_placeholder

    invalid_chars = r'[\/\\:*?"<>|]'
    return re.sub(invalid_chars, config.filename_sanitize_placeholder, value)


def sanitize_path(path: str, config: Config) -> str:
    """Sanitize a relative path that was made from sanitized values"""
    return simplify_path(path) if config.windows_filenames else path


def get_template_key(key: str, song: Song, config: Config) -> str:
    """Get a key from the song data"""

    if key == "ext":
        return config.format

    elif key in ["date_time", "datetime"]:
        return datetime.now().strftime(config.datetime_format)

    elif key == "date":
        return datetime.now().strftime(config.date_format)

    elif key == "time":
        return datetime.now().strftime(config.time_format)

    elif key.startswith("song_"):
        key = key[5:]

        if key == "artist":
            return song["artists"][0]["name"]
        elif key == "artists":
            return config.artist_separator.join(
                [artist["name"] for artist in song["artists"]]
            )
        return str(song[key])

    elif key.startswith("album_"):
        if "album" not in song:
            raise KeyError("Album data not available")
        key = key[6:]

        if key == "artist":
            return song["album"]["artists"][0]["name"]
        elif key == "artists":
            return config.artist_separator.join(
                [artist["name"] for artist in song["album"]["artists"]]
            )

        return str(song["album"][key])

    elif key.startswith("playlist_"):
        if "playlist" not in song:
            raise KeyError("Playlist data not available")
        key = key[9:]

        if key == "author":
            return song["playlist"]["authors"][0]["name"]
        elif key == "authors":
            return config.artist_separator.join(
                [author["name"] for author in song["playlist"]["authors"]]
            )

        return str(song["playlist"][key])

    raise KeyError(f"Unknown template key: '{key}'")


def check_template_keys(expr: str):
    """Check if the expression between a pair of braces only uses known keys"""
    # Text after '+' is an optional separator, empty keys supress the placeholder
    keys = [key for key in expr.split("+")[0].split("|") if key]

    if not keys:
        raise ValueError(f"No key specified in '{{{expr}}}'.")

    for key in keys:
        if key not in TEMPLATE_KEYS:
            matches = get_close_matches(key, TEMPLATE_KEYS, n=1)
            hint = f" Did you mean '{matches[0]}'?" if matches else ""
            raise ValueError(f"Unknown key '{key}'.{hint}")


def check_template(template: str):
    """Check if the output template string is correct."""
    if not template.endswith(".{ext}"):
        raise ValueError("Template string must end with '.{ext}'.")

    # Remove the extension placeholder
    template = template[:-6]

    if template.count("{") != template.count("}"):
        raise ValueError("Mismatched braces count.")

    i = 0
    while i < len(template):
        if template[i] == "{":
            open_pos = i  # Position in string where bracket was open
            close_pos = template.find("}", i + 1)  # Position where bracket is closed

            if close_pos == -1:
                raise ValueError("Braces are not properly closed.")

            if open_pos == close_pos - 1:
                raise ValueError("Empty braces are not allowed.")

            keys = template[open_pos + 1 : close_pos]
            if "{" in keys:
                raise ValueError("Nested braces are not allowed.")

            check_template_keys(keys)

            i = close_pos
        i += 1


def parse_template(template: str, song: Song, config: Config) -> str:
    """Parse and replace keys in the template string using song data."""

    def replace_key(match):
        expr = str(match.group(1))

        # Check for optional separator
        sep = expr.split("+")
        expr = sep[0]
        # Will be empty if no optional separator
        sep = sep[1] if len(sep) > 1 else ""

        keys = expr.split("|")
        for key in keys:
            try:
                value = sanitize_value(
                    value=get_template_key(key, song, config),
                    config=config,
                )
                if type(value) is str:
                    return value + sep
            except KeyError:
                pass

        # Supress the placeholder:
        #   - if the last key is empty
        #   - if the last key is an optional separator
        if keys[-1] == "" or (len(keys[-1]) > 0 and keys[-1][0] == "+"):
            return ""

        # No matching key found, return placeholder
        return config.unknown_placeholder

    pattern = r"\{([^{}]+)\}?"
    return sanitize_path(re.sub(pattern, replace_key, template), config)
