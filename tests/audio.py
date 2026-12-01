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


def si_snr(tools, reference, test, start: float = 0, end: float | None = None) -> float:
    """Scale-invariant SNR (dB) of test against reference (optionally only [start, end] seconds):
    how much of test is the reference signal, whatever its volume. Higher = cleaner."""
    import math

    ref, est = samples(tools, reference), samples(tools, test)
    n = min(len(ref), len(est))
    lo, hi = int(start * 48000), n if end is None else min(n, int(end * 48000))
    dot = sum(ref[i] * est[i] for i in range(lo, hi))
    ref_energy = sum(ref[i] * ref[i] for i in range(lo, hi))
    scale = dot / ref_energy
    target = sum((scale * ref[i]) ** 2 for i in range(lo, hi))
    error = sum((est[i] - scale * ref[i]) ** 2 for i in range(lo, hi))
    return float("inf") if error == 0 else 10 * math.log10(target / error)  # identical: infinitely clean


def alignment_report(tools, reference, test) -> str:
    """Diagnostics for a failing SI-SNR check: levels and the best time offset (needs numpy)."""
    try:
        import numpy as np
    except ImportError:
        return "(install numpy for alignment diagnostics)"
    ref = np.frombuffer(samples(tools, reference).tobytes(), np.float32)
    est = np.frombuffer(samples(tools, test).tobytes(), np.float32)
    n = min(len(ref), len(est))
    ref, est = ref[:n], est[:n]
    size = 1 << int(np.ceil(np.log2(2 * n)))
    corr = np.fft.irfft(np.fft.rfft(est, size) * np.conj(np.fft.rfft(ref, size)), size)
    lag = int(np.argmax(np.abs(corr)))
    lag = lag - size if lag > size // 2 else lag
    peak = corr[lag] / (np.linalg.norm(ref) * np.linalg.norm(est) + 1e-12)
    rms = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)  # noqa: E731
    return f"rms ref={rms(ref):.1f} dB est={rms(est):.1f} dB, best lag={lag} samples, normalized corr={peak:.3f}"
