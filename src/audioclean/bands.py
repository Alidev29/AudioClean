"""Give part of the removed noise back, separately below and above 4 kHz.

deep-filter's attenuation limit is a plain mix, out = (1-g)*cleaned + g*noisy (libDF/src/tract.rs),
so lighter cleaning is computed here instead of running deep-filter again. Per band:

    out = cleaned + g_low * lowpass(noisy - cleaned) + g_high * highpass(noisy - cleaned)

The voice in `cleaned` passes untouched; only the added-back noise is filtered.
"""

from pathlib import Path

from audioclean.levels import BAND_LIMITS, CROSSOVER_HZ, Level, share
from audioclean.tools import Tools


def mix_command(tools: Tools, noisy: Path, cleaned: Path, length: float, level: Level, out: Path) -> list:
    low, high = (share(db) for db in BAND_LIMITS[level])
    d = f"{length:.6f}".rstrip("0").rstrip(".")
    graph = ";".join([
        # deep-filter returns the part a little short: pad it back so both line up sample for sample
        f"[1:a]apad=whole_dur={d},atrim=end={d},asplit=2[c][c2]",
        "[0:a]atrim=end=" + d + "[n]",
        # removed = noisy - cleaned: the noise deep-filter took out (amix treats a negative weight
        # as positive, so the cleaned copy is flipped in polarity first)
        "[c2]aeval='-val(ch)':c=same[minus_c]",
        "[n][minus_c]amix=inputs=2:normalize=0[removed]",
        f"[removed]acrossover=split={CROSSOVER_HZ}[rlow][rhigh]",
        f"[c][rlow][rhigh]amix=inputs=3:weights=1 {low:.6f} {high:.6f}:normalize=0",
    ])
    return [tools.ffmpeg, "-v", "error", "-nostdin", "-y", "-i", noisy, "-i", cleaned,
            "-filter_complex", graph, "-c:a", "pcm_f32le", out]
