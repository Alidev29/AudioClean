"""Raise the cleaned audio to a standard loudness, a little and safely.

One constant gain per file (no compression), so speech keeps its natural rise and fall:
- target TARGET_LUFS; never lowers a file that is already loud enough;
- at most MAX_GAIN_DB, so leftover room tone isn't pushed up in very quiet recordings;
- a limiter keeps peaks under CEILING_DB, so nothing distorts (it is always on).
"""

import json
import re
from pathlib import Path

from audioclean.levels import CEILING_DB, MAX_GAIN_DB, TARGET_LUFS
from audioclean.tools import Tools


def measure_command(tools: Tools, wav: Path) -> list:
    """ffmpeg's loudnorm in measure-only use: prints a JSON report (with input_i) to stderr."""
    return [tools.ffmpeg, "-v", "info", "-nostats", "-nostdin", "-i", wav,
            "-af", f"loudnorm=I={TARGET_LUFS:g}:TP={CEILING_DB:g}:print_format=json", "-f", "null", "-"]


def parse_measured(stderr: str) -> float:
    block = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr)[-1]
    value = json.loads(block)["input_i"]
    return float("-inf") if value.strip() == "-inf" else float(value)


def gain_db(measured: float) -> float:
    if measured == float("-inf"):  # silence: nothing to raise
        return 0.0
    return min(max(TARGET_LUFS - measured, 0.0), MAX_GAIN_DB)


def audio_filter(gain: float, duration: float, sample_rate: int) -> str:
    """Gain (+ limiter), back to the original sample rate, and exactly the original length."""
    steps = []
    if gain > 0:
        steps.append(f"volume={gain:.2f}dB")
    # always on: even without a boost, noise given back per band can push peaks over the top
    ceiling = 10 ** (CEILING_DB / 20)  # -1.5 dB as a linear amplitude (0.8414)
    # latency=1: the limiter looks 5 ms ahead; without compensation the voice would lag the picture
    steps.append(f"alimiter=limit={ceiling:.4f}:level=disabled:latency=1")
    d = f"{duration:.6f}".rstrip("0").rstrip(".")
    steps.append(f"aresample={sample_rate},apad=whole_dur={d},atrim=end={d}")
    return ",".join(steps)
