from pathlib import Path

import pytest
from ytmusicapi.exceptions import YTMusicServerError, YTMusicUserError

from ytmusicdl import ytmusicdl
from ytmusicdl.config import Config
from ytmusicdl.download import SignInRequired
from ytmusicdl.presets import presets


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Prevent the YouTube Music client from being created"""
    monkeypatch.setattr(ytmusicdl, "YTMusic", lambda **kwargs: None)


@pytest.mark.parametrize(
    "template", ["{song_id}.{ext}", *(f"preset:{p}" for p in presets["output_template"])]
)
def test_accepts_valid_template(template):
    ytmusicdl.YTMusicDL(Config(output_template=template))


@pytest.mark.parametrize("template", ["{song_titel}.{ext}", "{song_title}.m4a"])
def test_rejects_invalid_template(template):
    with pytest.raises(ValueError, match="Invalid output template"):
        ytmusicdl.YTMusicDL(Config(output_template=template))


def test_does_not_modify_given_config():
    config = Config()
    ytmusicdl.YTMusicDL(config)
    assert config == Config()


def test_song_with_album_gets_index_and_explicit_from_album(monkeypatch):
    class FakeYTMusic:
        def get_watch_playlist(self, id, limit):
            album = {"id": "MPRE_test", "name": "Album"}
            return {"tracks": [{"videoId": id, "title": "Song", "album": album}]}

        def get_album(self, id):
            return {
                "audioPlaylistId": "OLAK5uy_x",
                "title": "Album",
                "type": "Album",
                "year": "2021",
                "duration_seconds": 100,
                "trackCount": 1,
                "artists": None,
                "thumbnails": [{"url": "https://img/x=s60", "width": 60}],
                "tracks": [
                    {
                        "videoId": "vid1",
                        "title": "Song",
                        "trackNumber": 3,
                        "isExplicit": True,
                    }
                ],
            }

    monkeypatch.setattr(ytmusicdl, "YTMusic", FakeYTMusic)
    ytmdl = ytmusicdl.YTMusicDL(Config(album_song_instead_of_video=False))
    monkeypatch.setattr(ytmdl, "album_data_cache", {})

    song = ytmdl.get_song_with_album("vid1")
    assert song["index"] == 3
    assert song["explicit"] is True
    assert song["album"]["compilation"] is True


def test_download_uses_its_own_config(monkeypatch):
    downloads = [{"url": "PLa", "cover_size": 100, "metadata": {"genre": "House"}}]
    ytmdl = ytmusicdl.YTMusicDL(Config(downloads=downloads))
    used = []

    def download_playlist(source):
        configs = ytmdl.config, ytmdl.parser.config, ytmdl.downloader.config
        assert configs[0] is configs[1] is configs[2]
        used.append((ytmdl.config.cover_size, ytmdl.config.metadata))
        if source["id"] == "PLa":
            raise RuntimeError("fail")

    monkeypatch.setattr(ytmdl, "download_playlist", download_playlist)

    # The normal config is restored, even after an error
    ytmdl.download_many(["https://music.youtube.com/playlist?list=PLa", "PLb"])
    assert used == [(100, {"genre": "House"}), (500, {})]


@pytest.mark.parametrize(
    "options, expected, lookups",
    [
        ({}, "Dance", 1),
        ({"metadata": {"genre": "Drum & Bass"}}, "Drum & Bass", 0),
        ({"genre_lookup": False}, None, 0),
        ({"genre_map": {"DANCE": "House", "Pop": "Rock"}}, "House", 1),
    ],
)
def test_genre_lookup_is_only_a_fallback(monkeypatch, options, expected, lookups):
    ytmdl = ytmusicdl.YTMusicDL(Config(**options))
    calls = []

    def find(song):
        calls.append(song)
        return "Dance"

    monkeypatch.setattr(ytmdl.itunes, "find_genre", find)
    assert ytmdl._get_genre({"title": "Song"}) == expected
    assert len(calls) == lookups


ARTIST_ID = "UC285VkDO4L7aMOiTrnzD8mw"


@pytest.fixture
def artist_client(monkeypatch):
    """Create clients for a fake artist, with the songs they download recorded"""
    # Titles of the songs on each release
    releases = {
        "MPRE_album": ["Song", "Broken"],
        "MPRE_single": ["SONG", "Song (Remix)"],
        "MPRE_old": ["Broken"],
        "MPRE_dup": ["Song"],
    }

    class FakeYTMusic:
        def get_artist(self, id):
            assert id == ARTIST_ID
            return {
                "name": "Artist",
                "singles": {
                    "browseId": "MPAD",
                    "params": "x",
                    "results": [{"browseId": "MPRE_single"}],
                },
                "albums": {"browseId": None, "results": [{"browseId": "MPRE_album"}]},
            }

        def get_artist_albums(self, browse_id, params, limit):
            assert limit is None
            ids = ["MPRE_error", "MPRE_single", "MPRE_old", "MPRE_dup"]
            return [{"browseId": id} for id in ids]

    def create(**options):
        ytmdl = ytmusicdl.YTMusicDL(Config(**options))
        ytmdl.downloaded = []

        def get_album_list(source):
            id = source["id"]
            songs = {
                f"{id}{title}": {"id": f"{id}{title}", "title": title}
                for title in releases[id]
            }
            return {"id": id, "title": id, "songs": songs}

        def download_song(song):
            if song["id"] == "MPRE_albumBroken":
                raise RuntimeError("fail")
            ytmdl.downloaded.append((song["album"]["id"], song["title"]))

        monkeypatch.setattr(ytmdl, "get_album_list", get_album_list)
        monkeypatch.setattr(ytmdl, "download_song", download_song)
        return ytmdl

    monkeypatch.setattr(ytmusicdl, "YTMusic", FakeYTMusic)
    return create


def test_artist_skips_singles_that_are_on_albums(artist_client):
    ytmdl = artist_client()
    ytmdl.download(ARTIST_ID)
    assert ytmdl.downloaded == [
        ("MPRE_album", "Song"),
        ("MPRE_single", "Song (Remix)"),
        # Failed to download from the album, so it's not a duplicate
        ("MPRE_old", "Broken"),
    ]


@pytest.mark.parametrize(
    "releases, expected",
    [
        (["albums"], {"MPRE_album"}),
        (["singles"], {"MPRE_single", "MPRE_old", "MPRE_dup"}),
    ],
)
def test_artist_releases_option(artist_client, releases, expected):
    ytmdl = artist_client(artist_releases=releases)
    ytmdl.download(ARTIST_ID)
    assert {album for album, _ in ytmdl.downloaded} == expected


@pytest.mark.parametrize("use_archive", [True, False])
@pytest.mark.parametrize(
    "options, expected", [({"name": "My: Mix"}, "My_ Mix.m3u"), ({}, "Title.m3u")]
)
def test_download_name_sets_playlist_file(
    monkeypatch, tmp_path, use_archive, options, expected
):
    ytmdl = ytmusicdl.YTMusicDL(
        Config(
            base_path=str(tmp_path),
            archive_file=str(tmp_path / "archive.json") if use_archive else None,
            downloads=[{"url": "PLa", **options}],
        )
    )
    song = {"id": "vid1", "title": "Song", "duration": 10}

    def get_playlist_info(source):
        return {"id": "PLa", "title": "Title", "source": source, "songs": {"vid1": song}}

    def download_song(song):
        if ytmdl.archive:
            ytmdl.archive.add_song("vid1", "Song", 10, "song.m4a")
        return "song.m4a"

    monkeypatch.setattr(ytmdl, "get_playlist_info", get_playlist_info)
    monkeypatch.setattr(ytmdl, "download_song", download_song)

    ytmdl.download("PLa")
    assert [file.name for file in tmp_path.glob("*.m3u")] == [expected]
    assert "song.m4a" in (tmp_path / expected).read_text()


VARIOUS = {"album": "Mix", "album_artist": "Various Artists"}


@pytest.mark.parametrize(
    "metadata, files, tags",
    [
        ({}, ["A/Single/1 - S1.m4a", "A/Single/1 - S2.m4a"], (1, 1, False)),
        (
            VARIOUS,
            ["Various Artists/Mix/1 - S1.m4a", "Various Artists/Mix/2 - S2.m4a"],
            (2, 2, True),
        ),
        ({"album": "Mix"}, ["A/Mix/1 - S1.m4a", "A/Mix/2 - S2.m4a"], (2, 2, False)),
        (
            {"album_artist": "Label"},
            ["Label/Single/1 - S1.m4a", "Label/Single/1 - S2.m4a"],
            (1, 1, False),
        ),
    ],
)
def test_playlist_as_album(monkeypatch, tmp_path, metadata, files, tags):
    ytmdl = ytmusicdl.YTMusicDL(
        Config(
            base_path=str(tmp_path),
            output_template="preset:artist_album_song",
            write_playlist_file=False,
            genre_lookup=False,
            itunes_lookup=False,
            downloads=[{"url": "PLa", "metadata": metadata}],
        )
    )
    artists = [{"name": "A", "id": "a"}]
    album = {"title": "Single", "artists": artists, "total": 1, "compilation": False}
    songs = {
        id: {"id": id, "title": id.upper(), "artists": artists, "duration": 10}
        for id in ("s1", "s2")
    }
    embedded = []

    def get_song_with_album(source):
        return {"index": 1, "album": album, "metadataFull": True}

    monkeypatch.setattr(
        ytmdl,
        "get_playlist_info",
        lambda source: {"id": "PLa", "title": "T", "source": source, "songs": songs},
    )
    monkeypatch.setattr(ytmdl, "get_song_with_album", get_song_with_album)
    monkeypatch.setattr(
        ytmusicdl.Downloader, "download_audio", lambda self, song, path: None
    )
    monkeypatch.setattr(
        ytmusicdl,
        "embed_metadata",
        lambda path, song, config: embedded.append((path, song)),
    )

    ytmdl.download("PLa")
    assert [path for path, _ in embedded] == [str(tmp_path / file) for file in files]

    song = embedded[1][1]
    result = song["index"], song["album"]["total"], song["album"]["compilation"]
    assert result == tags
    # The shared album is not modified
    assert album["title"] == "Single" and album["artists"] is artists


def test_album_is_added_to_song_without_one(monkeypatch):
    ytmdl = ytmusicdl.YTMusicDL(Config(metadata=VARIOUS))
    song = {"title": "Song"}
    ytmdl._override_album(song)
    assert song["album"]["title"] == "Mix"
    assert song["album"]["compilation"] is True


@pytest.mark.parametrize("limit, expected", [(2, 2), (5, 3)])
def test_playlist_limit_is_exact(monkeypatch, limit, expected):
    class FakeYTMusic:
        def get_playlist(self, id, limit):
            # Returns full pages, even if the limit is lower
            return {
                "id": id,
                "title": "T",
                "duration_seconds": 30,
                "trackCount": 3,
                "thumbnails": [{"url": "x=s60"}],
                "tracks": [{"videoId": f"vid{i}", "title": "S"} for i in range(3)],
            }

    monkeypatch.setattr(ytmusicdl, "YTMusic", FakeYTMusic)
    ytmdl = ytmusicdl.YTMusicDL(Config(playlist_limit=limit))
    songs = ytmdl.get_playlist_info("PLa")["songs"]
    assert list(songs) == [f"vid{i}" for i in range(expected)]


@pytest.mark.parametrize(
    "options, expected",
    [
        ({}, "Artist/Found/4 - Song.m4a"),
        ({"itunes_lookup": False}, "Artist/Unknown/Unknown - Song.m4a"),
        ({"metadata": {"album": "Mine"}}, "Artist/Mine/Unknown - Song.m4a"),
    ],
)
def test_missing_album_is_used_for_file_name(monkeypatch, tmp_path, options, expected):
    ytmdl = ytmusicdl.YTMusicDL(
        Config(
            base_path=str(tmp_path),
            output_template="preset:artist_album_song",
            skip_download=True,
            song_full_metadata=False,
            **options,
        )
    )
    artists = [{"name": "Artist", "id": "a"}]

    def add_album(song, cover_size):
        song["album"] = {"title": "Found", "artists": artists}
        song["index"] = 4

    monkeypatch.setattr(ytmdl.itunes, "add_album", add_album)
    song = {"id": "vid1", "title": "Song", "artists": artists, "duration": 10}
    song = {**song, "url": "x", "type": "audio", "source": {}}
    path = ytmdl.download_song(song)
    assert path == str(tmp_path / expected)


@pytest.mark.parametrize("use_archive", [True, False])
def test_interrupted_download_keeps_playlist(monkeypatch, tmp_path, use_archive):
    archive_file = str(tmp_path / "archive.json") if use_archive else None
    ytmdl = ytmusicdl.YTMusicDL(
        Config(base_path=str(tmp_path), archive_file=archive_file)
    )
    file = tmp_path / "Title.m3u"
    interrupt_at = None

    def download(*ids):
        songs = {id: {"id": id, "title": id, "duration": 10} for id in ids}
        source = {"id": "PLa", "type": "playlist", "url": "x"}
        ytmdl.download_playlist(
            {"id": "PLa", "title": "Title", "source": source, "songs": songs}
        )

    def download_song(song):
        if song["id"] == interrupt_at:
            raise KeyboardInterrupt()
        if ytmdl.archive:
            ytmdl.archive.add_song(
                song["id"], song["id"], 10, song["id"], exception_on_exists=False
            )
        return song["id"]

    monkeypatch.setattr(ytmdl, "download_song", download_song)

    # Without an existing playlist, the songs that were downloaded are saved
    interrupt_at = "b"
    with pytest.raises(KeyboardInterrupt):
        download("a", "b")
    assert file.read_text() == "#EXTM3U\n#EXTINF:10,a\na\n"

    interrupt_at = None
    download("a", "b")
    complete = file.read_text()

    interrupt_at = "a"
    with pytest.raises(KeyboardInterrupt):
        download("new", "a", "b")
    assert file.read_text() == complete
    if use_archive:
        assert ytmdl.archive.get_playlist("PLa")["songs"] == ["a", "b"]

    # The next full download adds the new song
    interrupt_at = None
    download("new", "a", "b")
    assert file.read_text() == complete.replace("#EXTM3U\n", "#EXTM3U\n#EXTINF:10,new\nnew\n")


@pytest.fixture
def limited_client(monkeypatch, tmp_path):
    """Create clients that can download playlists, without getting any audio"""

    def create(**options):
        ytmdl = ytmusicdl.YTMusicDL(
            Config(
                base_path=str(tmp_path),
                output_template="{song_title}.{ext}",
                song_full_metadata=False,
                itunes_lookup=False,
                genre_lookup=False,
                **options,
            )
        )

        def download_audio(self, song, path):
            Path(path).touch()

        def get_playlist_info(source):
            ids = {"PLa": ["a", "b", "c"], "PLb": ["d"]}[source["id"]]
            songs = {
                id: {"id": id, "title": id, "source": {}, "artists": [], "duration": 1}
                for id in ids
            }
            return {
                **{"id": source["id"], "title": source["id"]},
                **{"source": source, "songs": songs},
            }

        monkeypatch.setattr(ytmusicdl.Downloader, "download_audio", download_audio)
        monkeypatch.setattr(ytmusicdl, "embed_metadata", lambda *args: None)
        monkeypatch.setattr(ytmdl, "get_playlist_info", get_playlist_info)
        return ytmdl

    return create


def playlist_songs(file: Path) -> list[str]:
    return [line for line in file.read_text().splitlines() if line[0] != "#"]


def test_summary(limited_client, capsys):
    def summary(ytmdl, *sources) -> str:
        ytmdl.download_many(list(sources))
        output = capsys.readouterr().err
        return output.strip().splitlines()[-1].split(" ", 1)[1]

    simulated = limited_client(skip_download=True)
    assert summary(simulated, "PLb") == "Checked 1 song without downloading."

    ytmdl = limited_client(archive_file="archive.json")
    assert summary(ytmdl, "PLa") == "Downloaded 3 songs."
    # Each run is counted separately, and songs are only counted once
    assert summary(ytmdl, "PLb", "PLa", "PLb") == (
        "Downloaded 1 song, 3 already downloaded."
    )
    assert summary(ytmdl, "PLb") == "Nothing new was downloaded, 1 already downloaded."

    failing = summary(ytmdl, "https://example.com")
    assert failing == "Nothing new was downloaded, 1 error."
    # Errors from the previous run don't affect the next one
    assert ytmdl.download_many(["PLb"]) is True


def test_download_limit_continues_in_next_run(limited_client, tmp_path):
    options = {"download_limit": 2, "archive_file": "archive.json"}

    limited_client(**options).download_many(["PLa", "PLb"])
    # The archive is relative to the base path
    assert (tmp_path / "archive.json").exists()
    assert {file.name for file in tmp_path.glob("*.m4a")} == {"a.m4a", "b.m4a"}
    assert playlist_songs(tmp_path / "PLa.m3u") == ["a.m4a", "b.m4a"]
    assert not (tmp_path / "PLb.m3u").exists()

    # Songs that were already downloaded don't count
    limited_client(**options).download_many(["PLa", "PLb"])
    assert playlist_songs(tmp_path / "PLa.m3u") == ["a.m4a", "b.m4a", "c.m4a"]
    assert playlist_songs(tmp_path / "PLb.m3u") == ["d.m4a"]


def test_download_limit_keeps_playlist_without_archive(limited_client, tmp_path):
    (tmp_path / "PLa.m3u").write_text("existing")
    limited_client(download_limit=1).download_many(["PLa"])
    assert (tmp_path / "a.m4a").exists() and not (tmp_path / "b.m4a").exists()
    assert (tmp_path / "PLa.m3u").read_text() == "existing"


@pytest.mark.parametrize("use_archive", [True, False])
def test_sign_in_error_stops_everything(
    limited_client, monkeypatch, tmp_path, capsys, use_archive
):
    ytmdl = limited_client(archive_file="archive.json" if use_archive else None)
    if use_archive:
        ytmdl.archive.add_song("c", "c", 1, "c.m4a")
    tried = []

    def download_audio(self, song, path):
        tried.append(song["id"])
        raise SignInRequired("Sign in")

    monkeypatch.setattr(ytmusicdl.Downloader, "download_audio", download_audio)
    assert ytmdl.download_many(["PLa", "PLb"]) is False
    assert tried == ["a"]
    assert "Sign in" in capsys.readouterr().err
    # Songs that were already downloaded stay in the playlist
    if use_archive:
        assert playlist_songs(tmp_path / "PLa.m3u") == ["c.m4a"]
    else:
        assert not (tmp_path / "PLa.m3u").exists()


@pytest.fixture
def delays(monkeypatch) -> list[int]:
    delays = []
    monkeypatch.setattr(ytmusicdl.time, "sleep", delays.append)
    return delays


def test_failed_requests_are_retried(delays):
    results = [KeyError("contents"), {"title": "Album"}]

    def get_album(id):
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    ytmdl = ytmusicdl.YTMusicDL(Config())
    assert ytmdl._request(get_album, "MPRE") == {"title": "Album"}
    assert delays == [1]


@pytest.mark.parametrize(
    "error, expected, retries",
    [
        (KeyError("x" * 5000), "didn't return the expected data", 2),
        (YTMusicServerError("No content"), "No content", 2),
        (YTMusicUserError("Invalid"), "Invalid", 0),
    ],
)
def test_request_errors(delays, error, expected, retries):
    def fail():
        raise error

    with pytest.raises(Exception, match=expected) as e:
        ytmusicdl.YTMusicDL(Config())._request(fail)
    assert len(str(e.value)) < 300
    assert len(delays) == retries


def test_download_many_returns_success(limited_client, monkeypatch, capsys):
    ytmdl = limited_client()
    assert ytmdl.download_many(["PLa"]) is True

    def fail(*args):
        raise RuntimeError("fail")

    ytmdl = limited_client()
    monkeypatch.setattr(ytmusicdl.Downloader, "download_audio", fail)
    assert ytmdl.download_many(["PLb"]) is False
    output = capsys.readouterr().err
    assert "Finished playlist: 'PLb' (PLb), but 1 failed." in output


def test_unavailable_songs_are_skipped(limited_client, monkeypatch, tmp_path):
    ytmdl = limited_client()
    get_playlist_info = ytmdl.get_playlist_info

    def with_unavailable(source):
        playlist = get_playlist_info(source)
        song = {"id": "unknown_1", "title": "Gone", "type": "unavailable"}
        playlist["songs"] = {"unknown_1": song, **playlist["songs"]}
        return playlist

    monkeypatch.setattr(ytmdl, "get_playlist_info", with_unavailable)
    assert ytmdl.download_many(["PLb"]) is True
    assert [file.name for file in tmp_path.glob("*.m4a")] == ["d.m4a"]
