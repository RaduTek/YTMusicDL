[//]: # "# YTMusicDL"

<div align="center">

![YTMusicDL](other/YTMusicDL.png)

</div>

**This branch is for version 2.0, where the app is moving from a simple script to an object based design.**

Command line tool to download music from YT Music with appropriate metadata.

**Note:** This tool is still in its infancy, expect bugs. Please report any issues encountered with this tool.

## Setup

`ytmusicdl` is easy to set up and has been tested on Windows and Linux. Make sure the prerequisites listed below are installed on your system.

### Prerequisites:

- **Python** 3.13+ [(Official Website)](https://www.python.org/downloads/)
- **FFmpeg** (required by `yt-dlp`)
  - **For Windows**: must be added to `%PATH%` [(Recommended: yt_dlp provided builds - GitHub)](https://github.com/yt-dlp/FFmpeg-Builds)
  - **For Linux**: Install from your package manager
- **Deno** [(Official Website)](https://deno.com/) (used by `yt-dlp` to solve YouTube's JavaScript challenges, must be in `PATH`)
  - Without it, some formats may be missing and downloads may fail with `HTTP Error 403: Forbidden`

The required Python packages are installed automatically by `pip`:

- `yt-dlp[default]` [(GitHub)](https://github.com/yt-dlp/yt-dlp/) [(PyPI)](https://pypi.org/project/yt-dlp/)
- `ytmusicapi` [(GitHub)](https://github.com/sigma67/ytmusicapi) [(Documentation)](https://ytmusicapi.readthedocs.io/en/latest/index.html) [(PyPI)](https://pypi.org/project/ytmusicapi/)
- `mutagen` [(GitHub)](https://github.com/quodlibet/mutagen) [(PyPI)](https://pypi.org/project/mutagen/)
- `pillow` [(Official Website)](https://python-pillow.org/) [(PyPI)](https://pypi.org/project/Pillow/)

## Usage

    usage: ytmusicdl [-h] [-b PATH] [-f {opus,m4a}] [-q {medium,high}] [-o OUTPUT_TEMPLATE]
                     [--windows-filenames | --no-windows-filenames] [-a FILE]
                     [--cover-format {png,jpg}] [--genre GENRE] [--genre-lookup | --no-genre-lookup]
                     [--itunes-lookup | --no-itunes-lookup] [--join-artists | --no-join-artists]
                     [--cover-size SIZE] [--auth-file AUTH_FILE] [--cookies FILE]
                     [--cookies-from-browser BROWSER] [--download-limit COUNT]
                     [--playlist-limit COUNT] [--skip-download] [--overwrite-existing] [-v]
                     [--log FILE] [--log-verbose] [--hide-archive-message] [--print-config]
                     [URL ...]

    Download music from YouTube Music using YTMusicDL.

    positional arguments:
      URL                   List of URL(s) to download

    options:
      -h, --help            show this help message and exit
      -b, --base-path PATH  Base path for downloads (default: current directory)
      -f, --format {opus,m4a}
                            Audio output format (default: m4a)
      -q, --quality {medium,high}
                            Audio quality (default: medium)
      -o, --output-template OUTPUT_TEMPLATE
                            Output file path template (see documentation for format)
      --windows-filenames, --no-windows-filenames
                            Simplify file names for Windows, by removing emojis, accents and special
                            characters (default: disabled)
      -a, --archive FILE    Path to the archive file to keep track of downloaded items
      --cover-format {png,jpg}
                            Cover image format (default: jpg)
      --genre GENRE         Genre to set for all songs downloaded from the given URL(s)
      --genre-lookup, --no-genre-lookup
                            Look up genres on iTunes when no genre is set (default: enabled)
      --itunes-lookup, --no-itunes-lookup
                            Look up release dates, disc numbers and missing albums on iTunes (default:
                            enabled)
      --join-artists, --no-join-artists
                            Join multiple artists into a single metadata value, for players that only
                            support one (default: enabled)
      --cover-size SIZE     Size of the cover image in pixels (default: 500)
      --auth-file AUTH_FILE
                            Path to the authentication file (refer to ytmusicapi documentation for
                            generating this file)
      --cookies FILE        Path to the cookies file (used for yt-dlp audio download - check yt-dlp
                            documentation for more info)
      --cookies-from-browser BROWSER
                            Browser to extract cookies from (used for yt-dlp audio download - check
                            yt-dlp documentation for more info)
      --download-limit COUNT
                            Stop after downloading this many new songs (default: no limit)
      --playlist-limit COUNT
                            Only get this many songs from the start of each playlist (default: 5000)
      --skip-download       Skip the actual download, useful for testing or when you only want to
                            generate metadata
      --overwrite-existing  Overwrite existing files if they already exist
      -v, --verbose         Enable verbose output
      --log FILE            Path to the log file
      --log-verbose         Enable verbose output in the log file
      --hide-archive-message
                            Hide the 'already exists in archive' message when using the archive file
      --print-config        Print the current configuration in TOML format and exit
## Format and quality selection

Select the output format with the `-f` or `--format` option, and the quality with `-q` or `--quality`. The audio is saved as it is on YT Music, without converting it to another format.

| Format          | `medium` (default) | `high`              |
| --------------- | ------------------ | ------------------- |
| `m4a` (default) | AAC, 128 kbps      | AAC, 256 kbps       |
| `opus`          | Opus, ~140 kbps    | Opus, up to 256 kbps |

High quality needs a YT Music Premium account, set with `--cookies` or `--cookies-from-browser`. If a song isn't available in high quality, medium is used instead.

## Base path

Music is saved to the path given by the `-b` or `--base-path` option, or to the current working directory if it isn't given. The archive and log files are also relative to the base path, unless they are absolute paths.

## Output Template

The `-o` or `--output-template` option is used to indicate a template for the output file names, relative to the base path.

The template usually contains special sequences that are replaced with values for each download. <br>
The sequence is `{value_name}` and it can be combined with other characters, for example: `{song_title} - {song_artist} [{song_id}].{ext}` - this is the default output template.

Some values might not be available in certain cases, like music videos where album related data isn't available. If a value is not available, it will be replaced with the placeholder string `Unknown`.

If you wish to specify other values in case one isn't available, you can use the `|` character. <br>
Example: `{album_artist|song_artist}` will parse to either the album artist if available, song artist if available or the placeholder string `Unknown`.

If you want to supress the `Unknown` placeholder string, you can add an empty value to the end of the list. <br>
Example: `{album_artist|song_artist|}` will parse to an empty string if none of the values are available.

For more advanced templates, you can specify text to follow a value only if it is available using the `+` operator.
Notice that the value list ends in `|`, as we want to supress the placeholder string. <br>
Example: `{song_index|+ - }{song_title}.{ext}` will parse to `1 - Song Title.opus` if the song index is available, otherwise it will parse to `Song Title.opus`

Notice: The output template must end in `.{ext}`, as hard-coding a file extension would cause issues.

### Windows file names

By default, characters that aren't allowed in file names are replaced with `_`. Set `windows_filenames = true` or use `--windows-filenames` to get simpler names that work on Windows:

- `:`, `/`, `\` and `|` are replaced with `-`, while `*`, `?`, `<` and `>` are removed. `Title: Subtitle` becomes `Title - Subtitle`.
- Accents and special letters are replaced with basic ones, like `Você` with `Voce`. Quotes and dashes are simplified too.
- Emojis, symbols and invisible characters are removed.
- Dots at the end of folder names are removed, and names reserved by Windows, like `CON`, get a `_` prefix.

Other alphabets, like Cyrillic or Japanese, are kept. Only file and folder names are changed, not the tags. Songs that are already in the archive keep their current names.

### Available values for template

- Song related
  - `song_id`, `song_title`, `song_duration`, `song_year`
  - `song_type` - `audio` or `video`
  - `song_artist` - first song artist
  - `song_artists` - all song artists, separated by `artist_separator` (`; ` by default)
- Album related
  - `song_index` - song's index in an album
  - `album_total` - total number of songs in an album
  - `album_id`, `album_title`, `album_year`
  - `album_type` - `Album`, `Single` or `EP`, as seen on YT Music album page
  - `album_duration`
  - `album_artist` - first album artist
  - `album_artists` - all album artists, separated by `artist_separator` (`; ` by default)
- **Playlist related**
  - `song_playlist_index` - song's index in a playlist
  - `playlist_total` - total number of songs in a playlist
  - `playlist_id`, `playlist_title`
  - `playlist_author` - first playlist author
  - `playlist_authors` - all playlist authors, separated by `artist_separator` (`; ` by default)
  - `playlist_visibility` - `Public`, `Unlisted` or `Private`
- **Other**
  - `date`, `time`, `date_time` - date and/or approximate time of download
  - `ext` - **can only be used at the end of the template**

## Configuration file

Options can be set in a `ytmusicdl.toml` file, which is loaded from `~/.config` and then from the base path. Options given on the command line take priority.

```toml
# Lines starting with '#' are comments
format = "m4a"
cover_size = 600
output_template = "preset:artist_album_song"

# Use single quotes for Windows paths
archive_file = 'C:\Music\archive.json'
```

Use `--print-config` to see all options and their current values. The output can be saved as a config file.

Existing `ytmusicdl.json` files still work, but are ignored if there is a `ytmusicdl.toml` in the same directory.

### Settings for each download

Add a `[[downloads]]` section for each URL that needs its own options, after all other options:

```toml
format = "m4a"

[[downloads]]
name = "DnB"
url = "https://music.youtube.com/playlist?list=PLabc"
metadata = { genre = "Drum & Bass" }

[[downloads]]
url = "https://music.youtube.com/playlist?list=PLxyz"
output_template = "Mixes/{song_artist} - {song_title}.{ext}"
metadata = { genre = "House" }
```

- Running `ytmusicdl` without a URL downloads all of them.
- Running it with a URL only downloads that URL, using its options from the config file if there are any.
- `name` sets the file name of the playlist file, without the extension (`DnB.m3u` in this example). By default, the playlist's title is used. It can only be set for playlists, and doesn't change `{playlist_title}` in output templates.
- `metadata` sets tags to a fixed value for all songs. `genre`, `album` and `album_artist` are supported. To set the genre for a single run, use `--genre` instead.
- Options that apply to the whole run can't be set here, like `base_path`, `archive_file`, and the login and log options.
- Songs that were already downloaded are skipped, so their tags are not updated.

### Playlists as albums

To save a playlist of singles as one album, set its `album` and `album_artist`. Both are used for tags and output templates:

```toml
[[downloads]]
url = "https://music.youtube.com/playlist?list=PLabc"
write_playlist_file = false
metadata = { album = "Some Soundtrack", album_artist = "Various Artists" }
```

Setting `album` also numbers the songs by their position in the playlist. Setting `album_artist` to "Various Artists", or a name from `compilation_artists`, marks the album as a compilation.

### Artists

Use an artist's `https://music.youtube.com/channel/UC...` link to download all of their albums, singles and EPs. To only get some of them, set `artist_releases`, which can also be set for a single download:

```toml
artist_releases = ["albums"]  # or "singles", which includes EPs
```

Songs from singles and EPs are skipped if a song with the same title was downloaded from one of the artist's albums. Songs on compilations and on other artists' releases are only included if YT Music lists the release on the artist's page.

Artists can have hundreds of songs, so using an archive file and setting `cooldown_duration` (in seconds) is recommended.

### Genres

YT Music doesn't provide genres, so they are looked up on iTunes by artist and title. If there is no good match, the genre is left empty.

To rename genres from iTunes, add them to `genre_map` (upper and lower case are treated the same). It must be a single line, or a `[genre_map]` section after all other options and before any `[[downloads]]`:

```toml
genre_map = { "Jungle/Drum'n'bass" = "Drum & Bass", "Hip-Hop/Rap" = "Hip-Hop" }
```

It can also be set for a single download, which adds to the genres that apply to all downloads. To use the same genre for a whole download, set it with `metadata` as shown above. A genre that you set is always used instead of the one from iTunes, and isn't changed by `genre_map`.

### Other information from iTunes

These are also looked up on iTunes, if there is a match for the same version of the song:

- The full release date, which is saved instead of the year. It's only used if it has the same year as on YT Music, since iTunes can return the date of an earlier release.
- The disc number, if the song is on the same album on iTunes.
- The album, track number and cover, for songs that don't have an album on YT Music. Compilations are ignored.

To turn this off, set `itunes_lookup = false` or use `--no-itunes-lookup`.

Lookups send artist names and song titles to Apple. To not send anything, turn off both `itunes_lookup` and `genre_lookup`. Apple limits the number of requests, so songs are looked up at most once every 3 seconds.

### Compilations

Albums by "Various Artists" are marked as compilations in M4A files. To do the same for other album artists, such as record labels, add them to `compilation_artists` (upper and lower case are treated the same):

```toml
compilation_artists = ["Ministry of Sound", "Some Record Label"]
```

## Archive file

The archive file will store a list of song IDs that have been previously downloaded.
The file is written to after every song download.

To enable, provide either an absolute path, or a path relative to the base path to the `-a` or `--archive` option.

## Account options

Follow the instructions on [ytmusicapi documentation](https://ytmusicapi.readthedocs.io/en/latest/setup.html#authenticated-requests) to get your account headers ready for use with `ytmusicdl`.

Specify your JSON file containing account header data using the `--auth-file` option. This lets you use special placeholder IDs to download songs from your library:

- `library_songs` - Download songs from the Songs tab on the Library page
- `liked_songs` - Download your liked songs playlist

Most of the time you will be using `library_songs` as it includes liked songs and all available songs from albums added to your library.

## Download options

- Existing files are skipped, unless `--overwrite-existing` is used.
- `--skip-download` will not download the audio, but will still perform other actions.<br>
  Notice: any processed song will still be added to the archive even when using `--skip-download`.
- `--playlist-limit` only gets the given number of songs from the start of **each** playlist.
- `--download-limit` stops after downloading the given number of new songs. Songs that were already downloaded are not counted, so the next run continues with the rest.
- `--cover-format` and `--cover-size` set the format (`png` or `jpg`) and size of the cover art that is saved in the songs.

If YouTube asks to "confirm you're not a bot", the download stops, since the rest of the songs would fail too. Use `--cookies` or `--cookies-from-browser` to sign in, or try again later.

The exit code is 1 if anything failed to download, or if the download was interrupted. Songs that are no longer available on YT Music are skipped with a warning.

## Example commands

### Basic use

`ytmusicdl URL`

Downloads the specified URL to the current working directory in the default format (M4A) and quality (medium).

### Advanced use

`ytmusicdl -f "m4a" -b "Music" -a "archive.json" -o "{album_artist|song_artist}/{album_title|song_title}/{song_index|+ - }{song_title}.{ext}" URL [URL ...]`

Downloads the specified URL(s) with the following options:

- Selected format: `m4a`
- Base path: `Music` (relative to current working directory)
- Archive file `archive.json` (relative to base path)
- Output template: `{album_artist|song_artist}/{album_title|song_title}/{song_index|+ - }{song_title}.{ext}`
  - Example for audio-only song: `Album Artist/Album Title/1 - Song Title.ext`
  - Example for music video: `Song Artist/Song Title/Song Title.ext`

## Notes

- `ytmusicdl` will download music videos as **audio only**.

## Development

Install the package with its development tools, and run the same checks as on GitHub:

```sh
pip install -e . --group dev
ruff check .
pyright
pytest --cov=ytmusicdl
```
