"""Small measuring helpers for tests, using ffmpeg/ffprobe (no numpy)."""

import json
import re
import subprocess


def wav_duration(tools, path) -> float:
    out = subprocess.run([tools.ffprobe, "-v", "error", "-show_format", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def rms_db(tools, path, start: float, end: float) -> float:
    """RMS level (dBFS) of the [start, end] seconds of the first audio track, all channels."""
    proc = subprocess.run(
        [tools.ffmpeg, "-v", "info", "-nostats", "-i", path, "-map", "0:a:0",
         "-af", f"atrim={start}:{end},astats=measure_perchannel=none", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    return float(re.findall(r"RMS level dB: (-?[\d.]+|-inf)", proc.stderr)[-1])


def peak_db(tools, path) -> float:
    proc = subprocess.run(
        [tools.ffmpeg, "-v", "info", "-nostats", "-i", path, "-map", "0:a:0",
         "-af", "astats=measure_perchannel=none", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    return float(re.findall(r"Peak level dB: (-?[\d.]+|-inf)", proc.stderr)[-1])
