from importlib.metadata import version

from ytmusicdl.config import Config
from ytmusicdl.ytmusicdl import YTMusicDL

__all__ = ["Config", "YTMusicDL"]

__version__ = version("ytmusicdl")
