import pytest

from ytmusicdl.presets import fill_presets, presets
from ytmusicdl.template import check_template, parse_template, sanitize_value
from ytmusicdl.types import Song


@pytest.fixture
def song() -> Song:
    return Song(
        id="song123",
        title="Song Title",
        artists=[
            {"name": "Artist 1", "id": "a1"},
            {"name": "Artist 2", "id": "a2"},
        ],
        album={
            "id": "album123",
            "title": "Album Title",
            "year": 2021,
            "artists": [
                {"name": "Album Artist 1", "id": "b1"},
                {"name": "Album Artist 2", "id": "b2"},
            ],
        },
        duration=123,
        year=2021,
        type="audio",
        index=2,
    )


@pytest.mark.parametrize(
    "template",
    [
        "{song_title}.{ext}",
        "{album_title} [{album_id}] - {song_title}.{ext}",
        "{album_artist|song_artist|}.{ext}",
        "{playlist_author} {date_time}.{ext}",
        "{song_index|+ - }{song_title}.{ext}",
        *presets["output_template"].values(),
    ],
)
def test_check_template_accepts_valid(template):
    check_template(template)


@pytest.mark.parametrize(
    "template, error",
    [
        ("{song_title} - {song_artist}", "must end with"),
        ("{{{{{{song_title}.{ext}", "Mismatched braces"),
        ("{song_title.{ext}", "Mismatched braces"),
        ("{{song_title}}.{ext}", "Nested braces"),
        ("}song_title{.{ext}", "not properly closed"),
        ("{}.{ext}", "Empty braces"),
        ("{song_titel}.{ext}", "Unknown key 'song_titel'. Did you mean 'song_title'"),
        ("{song_title|foo}.{ext}", "Unknown key 'foo'"),
        ("{|}.{ext}", "No key specified"),
        ("{+ - }.{ext}", "No key specified"),
    ],
)
def test_check_template_rejects_invalid(template, error):
    with pytest.raises(ValueError, match=error):
        check_template(template)


@pytest.mark.parametrize(
    "template, expected",
    [
        ("{song_title} - {song_artist} [{song_id}].{ext}", "Song Title - Artist 1 [song123].m4a"),
        ("{song_artists}.{ext}", "Artist 1; Artist 2.m4a"),
        ("{album_title} ({album_year}).{ext}", "Album Title (2021).m4a"),
        ("{album_artists}.{ext}", "Album Artist 1; Album Artist 2.m4a"),
        ("{song_index|+ - }{song_title}.{ext}", "2 - Song Title.m4a"),
        # Falls through to the next key when the first has no value
        ("{playlist_title|album_title}.{ext}", "Album Title.m4a"),
        ("{playlist_title}.{ext}", "Unknown.m4a"),
    ],
)
def test_parse_template(template, expected, song, config):
    assert parse_template(template, song, config) == expected


def test_parse_template_sanitizes_values_but_keeps_template_separators(song, config):
    song["title"] = "AC/DC: Live?"
    assert (
        parse_template("{album_title}/{song_title}.{ext}", song, config)
        == "Album Title/AC_DC_ Live_.m4a"
    )


# Regression: used to return the song's artist
def test_album_artist_uses_album_artist(song, config):
    assert parse_template("{album_artist}.{ext}", song, config) == "Album Artist 1.m4a"


@pytest.mark.parametrize("preset", ["artist_album_song", "artist_albumyear_song"])
def test_folder_presets_use_album_artist(preset, song, config):
    template = presets["output_template"][preset]
    assert parse_template(template, song, config).startswith("Album Artist 1/")


@pytest.mark.parametrize("preset", ["artist_album_song", "artist_albumyear_song"])
def test_folder_presets_fall_back_to_song_artist(preset, song, config):
    # Without full metadata, albums only have an ID and a title
    del song["album"]["artists"]
    template = presets["output_template"][preset]
    assert parse_template(template, song, config).startswith("Artist 1/")


# Regression: unknown and empty keys used to raise TypeError
@pytest.mark.parametrize(
    "template, expected",
    [
        ("{foo}.{ext}", "Unknown.m4a"),
        ("{foo|song_title}.{ext}", "Song Title.m4a"),
        ("{song_title}{playlist_title|}.{ext}", "Song Title.m4a"),
        ("{playlist_index|+ - }{song_title}.{ext}", "Song Title.m4a"),
    ],
)
def test_parse_template_unknown_or_empty_keys(template, expected, song, config):
    assert parse_template(template, song, config) == expected


# Example from the README
def test_optional_separator_without_track_number(song, config):
    del song["index"]
    template = "{song_index|+ - }{song_title}.{ext}"
    assert parse_template(template, song, config) == "Song Title.m4a"


def test_sanitize_value_replaces_invalid_characters(config):
    assert sanitize_value(r'a/b\c:d*e?f"g<h>i|j', config) == "a_b_c_d_e_f_g_h_i_j"


def test_fill_presets_resolves_default(config):
    fill_presets(config)
    assert config.output_template == presets["output_template"]["default"]


def test_fill_presets_leaves_custom_template(config):
    config.output_template = "{song_title}.{ext}"
    fill_presets(config)
    assert config.output_template == "{song_title}.{ext}"


def test_fill_presets_rejects_unknown(config):
    config.output_template = "preset:nope"
    with pytest.raises(ValueError, match="Unknown preset key"):
        fill_presets(config)


@pytest.mark.parametrize(
    "value, expected",
    [
        ("Tudo O Que Você Podia Ser", "Tudo O Que Voce Podia Ser"),
        ("Forza Horizon 6: Hospital", "Forza Horizon 6 - Hospital"),
        ("Nu:Tone AC/DC a\\b|c", "Nu-Tone AC-DC a-b-c"),
        ('Who? *<Me>* "Hi" “Yo” It’s', "Who Me 'Hi' 'Yo' It's"),
        ("Metrik – Techtonic…", "Metrik - Techtonic..."),
        ("ÆON Øwn Łódź Straße Știință", "AEON Own Lodz Strasse Stiinta"),
        ("a\u200bb\u00a0 c\ufeff\td", "ab c d"),
        ("Fire 🔥 👍🏽 ❤️ 👨‍👩‍👧 🇷🇴 1️⃣ Song™", "Fire 1 Song"),
        ("Ｆｕｌｌ：Ｗｉｄｔｈ 𝐁𝐨𝐥𝐝", "Full-Width Bold"),
        # Accents are part of the letters in other alphabets
        ("Чайковский ガンダム 한국어", "Чайковский ガンダム 한국어"),
        ("🔥", "Unknown"),
        ("???", "Unknown"),
    ],
)
def test_windows_filenames_values(value, expected, config):
    config.windows_filenames = True
    assert sanitize_value(value, config) == expected


@pytest.mark.parametrize(
    "album, title, expected",
    [
        ("S.P.Y.", "Song.", "S.P.Y/Song..m4a"),
        ("...", "nul", "Unknown/_nul.m4a"),
        ("Con", "Console", "_Con/Console.m4a"),
        ("..", "a", "Unknown/a.m4a"),
    ],
)
def test_windows_filenames_paths(album, title, expected, song, config):
    config.windows_filenames = True
    song["album"]["title"] = album
    song["title"] = title
    assert parse_template("{album_title}/{song_title}.{ext}", song, config) == expected


def test_playlist_authors(song, config):
    song["playlist"] = {"authors": [{"name": "A", "id": "a"}, {"name": "B", "id": "b"}]}
    template = "{playlist_author} {playlist_authors} {playlist_title}.{ext}"
    assert parse_template(template, song, config) == "A A; B Unknown.m4a"
