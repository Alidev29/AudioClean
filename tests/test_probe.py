import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from audioclean.probe import NoAudio, parse_probe, probe
from audioclean.tools import ToolFailed, ToolMissing, Tools, find_tools, run

DATA = Path(__file__).parent / "data"


def load(name):
    return (DATA / f"probe_{name}.json").read_text(encoding="utf-8")


def test_parse_video_with_aac():
    info = parse_probe(load("video_aac"))
    assert info.has_video
    assert info.audio_stream == 0
    assert (info.sample_rate, info.channels, info.audio_codec) == (48000, 2, "aac")
    assert info.duration == pytest.approx(2.0, abs=0.1)


def test_parse_audio_only_mp3():
    info = parse_probe(load("mp3_cover"))
    assert (info.sample_rate, info.channels, info.audio_codec) == (44100, 2, "mp3")
    assert info.duration == pytest.approx(3.03, abs=0.01)


def test_cover_art_is_not_video():
    assert not parse_probe(load("mp3_cover")).has_video


def test_no_audio_raises_noaudio():
    with pytest.raises(NoAudio):
        parse_probe(load("video_noaudio"))


def test_run_raises_toolfailed_with_tail():
    with pytest.raises(ToolFailed) as err:
        run([sys.executable, "-c", "import sys; sys.stderr.write('boom\\n'); sys.exit(3)"])
    assert err.value.returncode == 3
    assert "boom" in err.value.tail


def test_run_returns_stderr():
    assert "hi" in run([sys.executable, "-c", "import sys; sys.stderr.write('hi')"])


def test_find_tools_missing_deep_filter(tmp_path, monkeypatch):
    monkeypatch.delenv("AUDIOCLEAN_DEEP_FILTER", raising=False)
    with pytest.raises(ToolMissing) as err:
        find_tools(tmp_path)
    assert err.value.name == "deep-filter"


def test_find_tools_prefers_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("AUDIOCLEAN_DEEP_FILTER", raising=False)
    exe = ".exe" if sys.platform == "win32" else ""
    for name in ("ffmpeg", "ffprobe", "deep-filter"):
        (tmp_path / f"{name}{exe}").write_bytes(b"x")
    tools = find_tools(tmp_path)
    assert tools == Tools(tmp_path / f"ffmpeg{exe}", tmp_path / f"ffprobe{exe}", tmp_path / f"deep-filter{exe}")


def test_deep_filter_env_override(tmp_path, monkeypatch):
    (tmp_path / "df").write_bytes(b"x")
    monkeypatch.setenv("AUDIOCLEAN_DEEP_FILTER", str(tmp_path / "df"))
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    assert find_tools(tmp_path / "empty").deep_filter == tmp_path / "df"


@pytest.mark.ffmpeg
def test_probe_real_file(tmp_path, ffmpeg_tools):
    f = tmp_path / "t.mp3"
    subprocess.run([ffmpeg_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=440:d=2",
                    "-ar", "44100", "-ac", "2", f], check=True)
    info = probe(ffmpeg_tools, f)
    assert (info.sample_rate, info.channels, info.audio_codec) == (44100, 2, "mp3")
    assert info.duration == pytest.approx(2.0, abs=0.1)


@pytest.mark.ffmpeg
def test_measure_audio_length_reads_packets(tmp_path, ffmpeg_tools):
    from audioclean.probe import measure_audio_length

    f = tmp_path / "raw.aac"  # ADTS: the container only guesses its duration
    subprocess.run([ffmpeg_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "anoisesrc=a=0.3:r=44100:d=5",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=10", "-filter_complex",
                    "[0][1]concat=n=2:v=0:a=1", "-c:a", "aac", f], check=True)
    assert measure_audio_length(ffmpeg_tools, f, 0) == pytest.approx(15, abs=0.1)


@pytest.mark.ffmpeg
def test_wav_seconds_exact(tmp_path, ffmpeg_tools):
    from audioclean.probe import wav_seconds

    f = tmp_path / "a.wav"
    subprocess.run([ffmpeg_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=440:d=0.505:r=48000",
                    "-c:a", "pcm_f32le", f], check=True)
    assert wav_seconds(f) == pytest.approx(0.505, abs=1e-4)
