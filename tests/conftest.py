import shutil
from pathlib import Path

import pytest

from audioclean.tools import Tools


@pytest.fixture
def ffmpeg_tools():
    """Real ffmpeg/ffprobe from PATH; deep_filter points nowhere useful. Skips if ffmpeg is missing."""
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not (ffmpeg and ffprobe):
        pytest.skip("ffmpeg/ffprobe not on PATH")
    return Tools(Path(ffmpeg), Path(ffprobe), Path("deep-filter-missing"))


@pytest.fixture
def fake_tools(ffmpeg_tools, monkeypatch):
    """Real ffmpeg/ffprobe plus the fake deep-filter (Linux/macOS only: it is a script)."""
    import sys

    if sys.platform == "win32":
        pytest.skip("the fake deep-filter is a script; Windows CI tests the real tool")
    monkeypatch.delenv("FAKE_DF_FAIL", raising=False)
    return Tools(ffmpeg_tools.ffmpeg, ffmpeg_tools.ffprobe, Path(__file__).parent / "fake_deep_filter.py")
