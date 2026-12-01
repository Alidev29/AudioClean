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


def samples(tools, path) -> "array.array":
    """First audio track as mono 48 kHz floats."""
    import array

    raw = subprocess.run([tools.ffmpeg, "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "48000",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return array.array("f", raw)


def si_snr(tools, reference, test) -> float:
    """Scale-invariant SNR (dB) of test against reference: how much of test is the reference
    signal, whatever its volume. Higher = cleaner."""
    import math

    ref, est = samples(tools, reference), samples(tools, test)
    n = min(len(ref), len(est))
    dot = sum(ref[i] * est[i] for i in range(n))
    ref_energy = sum(ref[i] * ref[i] for i in range(n))
    scale = dot / ref_energy
    target = sum((scale * ref[i]) ** 2 for i in range(n))
    error = sum((est[i] - scale * ref[i]) ** 2 for i in range(n))
    return 10 * math.log10(target / error)
