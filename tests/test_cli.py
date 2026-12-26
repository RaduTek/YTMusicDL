import json
import sys
import tomllib

import pytest

from ytmusicdl import cli
from ytmusicdl.config import Config


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Run the CLI with isolated config files, returning the config it would use"""
    home, base = tmp_path / "home", tmp_path / "base"
    (home / ".config").mkdir(parents=True)
    base.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(base)

    created = []
    downloaded = []

    class FakeYTMusicDL:
        def __init__(self, config):
            created.append(config)

        def download_many(self, urls):
            downloaded.extend(urls)
            return "fail" not in urls

    monkeypatch.setattr(cli, "YTMusicDL", FakeYTMusicDL)

    def _run(*args, global_config=None, local_config=None) -> Config | None:
        if global_config is not None:
            (home / ".config/ytmusicdl.json").write_text(json.dumps(global_config))
        if local_config is not None:
            (base / "ytmusicdl.json").write_text(json.dumps(local_config))
        monkeypatch.setattr(sys, "argv", ["ytmusicdl", *args])
        downloaded.clear()
        cli.main()
        return created[-1] if created else None

    _run.downloaded = downloaded
    return _run


def test_defaults(run):
    assert run("abc") == Config(urls=["abc"])


def test_no_urls(run):
    assert run().urls == []


def test_config_file_precedence(run):
    config = run(
        "--cover-size",
        "300",
        global_config={"format": "opus", "cover_size": 100, "emojis": False},
        local_config={"cover_size": 200, "emojis": True},
    )
    assert config == Config(format="opus", cover_size=300, emojis=True)


def test_explicit_default_value_overrides_config_file(run):
    assert run("-f", "m4a", global_config={"format": "opus"}).format == "m4a"


def test_flags(run):
    config = run("-v", "--overwrite-existing", "--no-join-artists")
    assert config == Config(
        verbose=True, skip_existing=False, metadata_join_artists=False
    )


def test_print_config(run, capsys):
    assert run("--print-config", global_config={"format": "opus"}) is None
    assert tomllib.loads(capsys.readouterr().out)["format"] == "opus"


def test_toml_config_files(run, tmp_path):
    (tmp_path / "home/.config/ytmusicdl.toml").write_text('format = "opus"')
    (tmp_path / "base/ytmusicdl.toml").write_text("cover_size = 200")
    assert run() == Config(format="opus", cover_size=200)


def test_toml_is_preferred_over_json(run, tmp_path, capsys):
    (tmp_path / "base/ytmusicdl.toml").write_text("cover_size = 200")
    assert run(local_config={"cover_size": 300}).cover_size == 200
    assert "Ignoring" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args, files, error",
    [
        (["-q", "high"], {}, "Configuration error"),
        ([], {"global_config": {"format": "mp3"}}, "Error loading global config"),
        ([], {"local_config": {"nope": 1}}, "Error loading local config"),
    ],
)
def test_errors_exit(run, capsys, args, files, error):
    with pytest.raises(SystemExit) as exit:
        run(*args, **files)
    assert exit.value.code == 1
    assert error in capsys.readouterr().err


DOWNLOADS = [
    {"url": "PLa", "metadata": {"genre": "House"}},
    {"url": "PLb", "cover_size": 100},
]


def test_no_urls_downloads_everything_configured(run):
    run(
        global_config={"urls": ["PLa", "abc"], "downloads": DOWNLOADS[:1]},
        local_config={"downloads": DOWNLOADS[1:]},
    )
    assert run.downloaded == ["PLa", "abc", "PLb"]


def test_given_url_does_not_download_other_configured_downloads(run):
    config = run("PLa", local_config={"downloads": DOWNLOADS})
    assert run.downloaded == ["PLa"]
    assert config.downloads == DOWNLOADS


def test_genre_overrides_configured_genre(run):
    config = run("PLa", "--genre", "Techno", local_config={"downloads": DOWNLOADS})
    assert config.metadata == {"genre": "Techno"}
    assert config.downloads[0]["metadata"] == {}


def test_genre_requires_url(run, capsys):
    with pytest.raises(SystemExit):
        run("--genre", "Techno")
    assert "--genre requires" in capsys.readouterr().err


def test_exit_code_after_failed_download(run):
    with pytest.raises(SystemExit) as e:
        run("fail")
    assert e.value.code == 1
