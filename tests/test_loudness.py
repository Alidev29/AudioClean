import subprocess

import pytest

from audioclean.loudness import audio_filter, gain_db, measure_command, parse_measured
from audioclean.tools import run
from tests.audio import peak_db

SAMPLE = """size=N/A time=00:00:00.10 bitrate=N/A speed=2.41x
[Parsed_loudnorm_0 @ 0x5603163ec500]
{
\t"input_i" : "-27.31",
\t"input_tp" : "-18.06",
\t"normalization_type" : "dynamic",
\t"target_offset" : "-0.05"
}
"""


def test_gain_raises_quiet():
    assert gain_db(-24.0) == 8.0


def test_gain_never_lowers():
    assert gain_db(-10.0) == 0.0


def test_gain_capped():
    assert gain_db(-40.0) == 12.0


def test_silence():
    assert gain_db(float("-inf")) == 0.0


def test_parse_measured():
    assert parse_measured(SAMPLE) == -27.31
    assert parse_measured(SAMPLE.replace("-27.31", "-inf")) == float("-inf")


def test_limiter_always_guards_peaks():
    """Even with no boost: giving noise back per band can push a loud file's peaks over the top."""
    f = audio_filter(0.0, 10, 48000)
    assert "volume" not in f and "alimiter=limit=0.8414" in f and "latency=1" in f
    f = audio_filter(5.0, 10, 48000)
    assert "volume=5.00dB" in f and "limit=0.8414" in f


def test_filter_restores_rate_and_length():
    f = audio_filter(0.0, 12.5, 44100)
    assert "aresample=44100" in f and "apad=whole_dur=12.5" in f and "atrim=end=12.5" in f


def _measure(tools, path):
    return parse_measured(run(measure_command(tools, path)))


@pytest.mark.ffmpeg
def test_quiet_file_lands_on_target(tmp_path, ffmpeg_tools):
    quiet = tmp_path / "q.wav"
    subprocess.run([ffmpeg_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "anoisesrc=c=pink:a=0.2:d=20",
                    "-ar", "48000", "-c:a", "pcm_f32le", quiet], check=True)
    measured = _measure(ffmpeg_tools, quiet)
    assert -36 < measured < -24
    out = tmp_path / "o.wav"
    run([ffmpeg_tools.ffmpeg, "-v", "error", "-y", "-i", quiet,
         "-af", audio_filter(gain_db(measured), 20.0, 48000), "-c:a", "pcm_f32le", out])
    assert _measure(ffmpeg_tools, out) == pytest.approx(-16.0, abs=1.0)
    assert peak_db(ffmpeg_tools, out) <= -1.3


@pytest.mark.ffmpeg
def test_boost_does_not_shift_audio_in_time(tmp_path, ffmpeg_tools):
    """The limiter must not delay the sound (it would put the voice behind the picture)."""
    from tests.audio import si_snr

    src = tmp_path / "s.wav"
    subprocess.run([ffmpeg_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "anoisesrc=c=white:a=0.05:d=3:r=48000",
                    "-c:a", "pcm_f32le", src], check=True)
    out = tmp_path / "o.wav"
    run([ffmpeg_tools.ffmpeg, "-v", "error", "-y", "-i", src, "-af", audio_filter(6.0, 3.0, 48000),
         "-c:a", "pcm_f32le", out])
    assert si_snr(ffmpeg_tools, src, out) > 30  # same signal, same timing (only louder)
