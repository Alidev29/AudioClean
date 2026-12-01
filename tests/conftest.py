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
