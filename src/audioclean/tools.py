"""Find the bundled command-line tools and run them without a console window."""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from audioclean import paths

EXE = ".exe" if sys.platform == "win32" else ""
# Without this, every ffmpeg call from pythonw.exe would flash a black window on Windows.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(frozen=True)
class Tools:
    ffmpeg: Path
    ffprobe: Path
    deep_filter: Path


class ToolMissing(Exception):
    def __init__(self, name: str):
        super().__init__(f"{name} not found")
        self.name = name


class ToolFailed(Exception):
    def __init__(self, tool: str, returncode: int, tail: str):
        super().__init__(f"{tool} failed (exit {returncode}): {tail}")
        self.tool, self.returncode, self.tail = tool, returncode, tail


def _find(folder: Path, name: str, use_path: bool) -> Path:
    own = folder / f"{name}{EXE}"
    if own.is_file():
        return own
    found = shutil.which(name) if use_path else None  # running from source: use the system ffmpeg
    if found:
        return Path(found)
    raise ToolMissing(name)


def find_tools(folder: Path | None = None) -> Tools:
    folder = folder or paths.tools_dir()
    env_df = os.environ.get("AUDIOCLEAN_DEEP_FILTER")
    deep_filter = Path(env_df) if env_df else _find(folder, "deep-filter", use_path=False)
    if not deep_filter.is_file():
        raise ToolMissing("deep-filter")
    return Tools(_find(folder, "ffmpeg", True), _find(folder, "ffprobe", True), deep_filter)


def run(cmd: list[str | Path], stdout: bool = False) -> str:
    """Run a tool; return its stderr (or stdout if asked). Non-zero exit raises ToolFailed."""
    proc = subprocess.run(
        [str(c) for c in cmd],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
    )
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-20:])
        raise ToolFailed(Path(str(cmd[0])).stem, proc.returncode, tail)
    return proc.stdout if stdout else proc.stderr
