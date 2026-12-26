from pathlib import Path

import pytest

from ytmusicdl import download
from ytmusicdl.download import Downloader


@pytest.mark.parametrize(
    "name", ["Song.m4a", "a.m4a/b.m4a.m4a", "100% (50%(id)s).m4a", "S.P.Y.m4a"]
)
def test_audio_is_saved_to_output_path(monkeypatch, tmp_path, config, name):
    class FakeYoutubeDL:
        def __init__(self, options):
            self.path = options["outtmpl"]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def download(self, urls):
            # Placeholders in the name must be escaped
            assert "%" not in self.path.replace("%%", "")
            # An extension that is already there would be replaced
            assert self.path.endswith(".temp")
            path = Path(self.path.replace("%%", "%") + ".m4a")
            path.parent.mkdir(exist_ok=True)
            path.touch()
            return 0

    monkeypatch.setattr(download, "YoutubeDL", FakeYoutubeDL)
    song = {"title": "Song", "source": {"url": "x"}}
    Downloader(config).download_audio(song, str(tmp_path / name))
    files = [file for file in tmp_path.rglob("*") if file.is_file()]
    assert files == [tmp_path / name]
