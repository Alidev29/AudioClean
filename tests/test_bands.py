import subprocess

import pytest

from audioclean.bands import mix_command
from audioclean.levels import BAND_LIMITS, CROSSOVER_HZ, DF_ARGS, Level, share
from audioclean.tools import Tools, run
from tests.audio import rms_db, si_snr


def test_band_limits_and_one_full_strength_pass():
    assert CROSSOVER_HZ == 4000
    assert BAND_LIMITS == {Level.NORMAL: (None, 18), Level.LIGHT: (30, 6), Level.STRONG: (None, 18)}
    assert DF_ARGS == {Level.NORMAL: ["-a", "100"], Level.LIGHT: ["-a", "100"], Level.STRONG: ["-a", "100", "--pf"]}


def test_share_is_deep_filters_own_formula():
    assert share(None) == 0
    assert share(18) == pytest.approx(0.1259, abs=1e-4)
    assert share(6) == pytest.approx(0.5012, abs=1e-4)


def test_mix_command_shape(tmp_path):
    tools = Tools(tmp_path / "ffmpeg", tmp_path / "ffprobe", tmp_path / "df")
    cmd = [str(c) for c in mix_command(tools, tmp_path / "n.wav", tmp_path / "c.wav", 12.5, Level.LIGHT,
                                       tmp_path / "o.wav")]
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "apad=whole_dur=12.5" in graph and "acrossover=split=4000" in graph
    assert "weights=1 0.031623 0.501187" in graph


def _wav(tools, path, source):
    subprocess.run([tools.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", source, "-ar", "48000",
                    "-c:a", "pcm_f32le", path], check=True)
    return path


def _band(tools, src, out, f):
    subprocess.run([tools.ffmpeg, "-v", "error", "-y", "-i", src, "-af", f, "-c:a", "pcm_f32le", out], check=True)
    return out


@pytest.mark.ffmpeg
@pytest.mark.parametrize("level,low_db,high_db", [(Level.NORMAL, None, 18), (Level.LIGHT, 30, 6)])
def test_removed_noise_comes_back_per_band(tmp_path, ffmpeg_tools, level, low_db, high_db):
    """cleaned = silence, so the output is exactly the noise that each band gets back."""
    noisy = _wav(ffmpeg_tools, tmp_path / "n.wav", "anoisesrc=c=white:a=0.3:d=4:r=48000")
    cleaned = _wav(ffmpeg_tools, tmp_path / "c.wav", "anullsrc=r=48000:cl=mono:d=4")
    out = tmp_path / "o.wav"
    run(mix_command(ffmpeg_tools, noisy, cleaned, 4.0, level, out))
    lp, hp = "lowpass=f=1500,lowpass=f=1500", "highpass=f=9000,highpass=f=9000"  # well inside each band
    low_in = rms_db(ffmpeg_tools, _band(ffmpeg_tools, noisy, tmp_path / "nl.wav", lp), 0.5, 3.5)
    low_out = rms_db(ffmpeg_tools, _band(ffmpeg_tools, out, tmp_path / "ol.wav", lp), 0.5, 3.5)
    high_in = rms_db(ffmpeg_tools, _band(ffmpeg_tools, noisy, tmp_path / "nh.wav", hp), 0.5, 3.5)
    high_out = rms_db(ffmpeg_tools, _band(ffmpeg_tools, out, tmp_path / "oh.wav", hp), 0.5, 3.5)
    assert high_in - high_out == pytest.approx(high_db, abs=1.0)
    if low_db is None:
        assert low_in - low_out > 40  # nothing added back below 4 kHz
    else:
        assert low_in - low_out == pytest.approx(low_db, abs=1.0)


@pytest.mark.ffmpeg
def test_nothing_removed_means_output_equals_input(tmp_path, ffmpeg_tools):
    noisy = _wav(ffmpeg_tools, tmp_path / "n.wav", "anoisesrc=c=pink:a=0.3:d=3:r=48000")
    out = tmp_path / "o.wav"
    run(mix_command(ffmpeg_tools, noisy, noisy, 3.0, Level.NORMAL, out))
    assert si_snr(ffmpeg_tools, noisy, out) > 40  # the voice (cleaned) passes untouched
