import pytest

from ytmusicdl import ytmusicdl
from ytmusicdl.config import Config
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
    ],
)
def test_genre_lookup_is_only_a_fallback(monkeypatch, options, expected, lookups):
    ytmdl = ytmusicdl.YTMusicDL(Config(**options))
    calls = []

    def find(song):
        calls.append(song)
        return "Dance"

    monkeypatch.setattr(ytmdl.genre_lookup, "find", find)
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
