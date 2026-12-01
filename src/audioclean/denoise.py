"""The deep-filter (DeepFilterNet 3) command line."""

from pathlib import Path

from audioclean.levels import DF_ARGS, Level
from audioclean.tools import Tools


def denoise_command(tools: Tools, wav: Path, out_dir: Path, level: Level, df_args: list[str] | None = None) -> list:
    """deep-filter writes out_dir/<wav.name> (16-bit WAV, same rate as the input).

    -D removes the delay the model adds, so the cleaned audio stays in sync with the video.
    """
    return [tools.deep_filter, "-D", *(df_args if df_args is not None else DF_ARGS[level]), "-o", out_dir, wav]
