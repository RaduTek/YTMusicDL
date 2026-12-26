"""Simplifies names for Windows, see the windows_filenames option"""

import re
import unicodedata

# Letters and symbols that Unicode doesn't decompose into basic characters
REPLACEMENTS = str.maketrans(
    {
        **{"Æ": "AE", "æ": "ae", "Œ": "OE", "œ": "oe", "ß": "ss", "ẞ": "SS"},
        **{"Ø": "O", "ø": "o", "Đ": "D", "đ": "d", "Ð": "D", "ð": "d"},
        **{"Þ": "Th", "þ": "th", "Ł": "L", "ł": "l", "Ħ": "H", "ħ": "h"},
        **{"ı": "i", "ĸ": "k", "Ŋ": "N", "ŋ": "n", "Ŧ": "T", "ŧ": "t", "ə": "e"},
        **dict.fromkeys("‘’‚‛′`´“”„‟″«»\"", "'"),
        **dict.fromkeys("‐‑‒–—―−⁄∕•·", "-"),
        **{"×": "x", "♯": "#", "♭": "b"},
    }
)

# Symbols (including emojis), and control, invisible and unassigned characters
REMOVED_CATEGORIES = {"So", "Cc", "Cf", "Cs", "Co", "Cn"}
SKIN_TONES = range(0x1F3FB, 0x1F400)

# Names that Windows reserves for devices, with any extension
RESERVED_NAME = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])\s*(\.|$)", re.I)


def _is_removed(char: str) -> bool:
    return unicodedata.category(char) in REMOVED_CATEGORIES or ord(char) in SKIN_TONES


def _simplify_unicode(value: str) -> str:
    """Remove emojis and invisible characters, and use basic letters where possible.
    Other alphabets are kept, as there is no simple replacement for them."""
    # Tabs and line breaks would otherwise be removed as control characters
    value = re.sub(r"\s", " ", value).translate(REPLACEMENTS)
    value = "".join(char for char in value if not _is_removed(char))
    value = unicodedata.normalize("NFKD", value)

    result = []
    base = ""
    for char in value:
        if unicodedata.category(char) in ("Mn", "Me"):
            # Accents are only removed from basic characters, since they can be
            # essential in other alphabets. Variation selectors are invisible.
            if base.isascii() or unicodedata.name(char, "").startswith("VARIATION"):
                continue
        else:
            base = char
        result.append(char)

    # Decomposing can result in more characters to replace
    return unicodedata.normalize("NFC", "".join(result).translate(REPLACEMENTS))


def simplify_value(value: str) -> str:
    """Simplify a value to be used in a filename. Can return an empty string."""
    value = _simplify_unicode(value)

    # 'Title: Subtitle' reads better as 'Title - Subtitle'
    value = re.sub(r"\s*:\s+", " - ", value)
    value = re.sub(r"[:/\\|]", "-", value)
    value = re.sub(r'[*?"<>]', "", value)

    value = re.sub(r"\s+", " ", value).strip()

    # Only dots can't be a name, and '..' would be the parent folder
    return value if value.strip(". ") else ""


def simplify_path(path: str) -> str:
    """Make sure each part of a relative path is a valid name on Windows"""
    parts = []
    for part in path.split("/"):
        if part not in (".", ".."):
            # Windows ignores dots and spaces at the end of names
            part = part.strip(" ").rstrip(". ") or ("_" if part else "")
            if RESERVED_NAME.match(part):
                part = "_" + part
        parts.append(part)

    return "/".join(parts)
