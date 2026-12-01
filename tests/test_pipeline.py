import array
import os
import subprocess
import wave
from pathlib import Path

import pytest

from audioclean import pipeline
from audioclean.levels import Level
from audioclean.pipeline import arabic_reason, clean_file
from audioclean.probe import NoAudio, probe
from audioclean.tools import ToolFailed, ToolMissing, Tools
from tests.audio import alignment_report, peak_db, si_snr, wav_duration

pytestmark = pytest.mark.ffmpeg


def make(tools, out: Path, *args):
    subprocess.run([tools.ffmpeg, "-v", "error", "-y", *args, out], check=True)
    return out


def video(tools, out, audio="sine=440", seconds=3, channels=2):
    return make(tools, out, "-f", "lavfi", "-i", f"testsrc=d={seconds}:s=160x120:r=10",
                "-f", "lavfi", "-i", audio if ":d=" in audio else f"{audio}:d={seconds}",
                "-ac", str(channels), "-c:v", "mpeg4", "-c:a", "aac", "-shortest")


def streamhash(tools, path):
    return subprocess.run([tools.ffmpeg, "-v", "error", "-i", path, "-map", "0:v", "-c", "copy", "-f", "streamhash",
                           "-"], capture_output=True, text=True, check=True).stdout


def test_cleans_mp3_next_to_original(fake_tools, tmp_path):
    src = make(fake_tools, tmp_path / "x.mp3", "-f", "lavfi", "-i", "sine=440:d=3", "-ar", "44100")
    before = src.read_bytes()
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert out == tmp_path / "x_clean.mp3"
    assert wav_duration(fake_tools, out) == pytest.approx(wav_duration(fake_tools, src), abs=0.05)
    assert src.read_bytes() == before
    assert probe(fake_tools, out).sample_rate == 44100
    assert not (tmp_path / "work").exists()


def test_arabic_name_with_spaces(fake_tools, tmp_path):
    folder = tmp_path / "ملفات صوت"
    folder.mkdir()
    src = video(fake_tools, folder / "مقابلة 1.mp4")
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert out == folder / "مقابلة 1_clean.mp4" and out.exists()
    assert streamhash(fake_tools, src) == streamhash(fake_tools, out)


def test_short_clip_keeps_length(fake_tools, tmp_path):
    src = make(fake_tools, tmp_path / "s.wav", "-f", "lavfi", "-i", "sine=440:d=0.505", "-ar", "48000")
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert wav_duration(fake_tools, out) == pytest.approx(0.505, abs=0.02)


def test_silent_audio_gets_no_gain(fake_tools, tmp_path):
    src = make(fake_tools, tmp_path / "z.wav", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "2")
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert out.exists() and peak_db(fake_tools, out) == float("-inf")


def test_video_without_audio(fake_tools, tmp_path):
    src = make(fake_tools, tmp_path / "n.mp4", "-f", "lavfi", "-i", "testsrc=d=2:s=64x64", "-c:v", "mpeg4")
    with pytest.raises(NoAudio) as err:
        clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert arabic_reason(err.value) == "لا يوجد صوت في الملف"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["n.mp4"]


def test_tool_failure_cleans_up(fake_tools, tmp_path, monkeypatch):
    src = make(fake_tools, tmp_path / "x.wav", "-f", "lavfi", "-i", "sine=440:d=2")
    monkeypatch.setenv("FAKE_DF_FAIL", "1")
    with pytest.raises(ToolFailed):
        clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x.wav"]


def test_encode_failure_leaves_no_partial(fake_tools, tmp_path, monkeypatch):
    src = make(fake_tools, tmp_path / "x.wav", "-f", "lavfi", "-i", "sine=440:d=2")
    real = pipeline.encode_command
    # write a partial output, then fail (like a full disk in the middle of the encode)
    monkeypatch.setattr(pipeline, "encode_command", lambda *a: real(*a)[:-1] + ["-t", "0.5", a[-1], "-badflag"])
    with pytest.raises(ToolFailed):
        clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x.wav"]


def test_six_channel_video_keeps_channels(fake_tools, tmp_path):
    src = video(fake_tools, tmp_path / "s.mp4", channels=6)
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert probe(fake_tools, out).channels == 6


def test_parts_reported(fake_tools, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "CHUNK_SECONDS", 10.0)
    src = make(fake_tools, tmp_path / "l.wav", "-f", "lavfi", "-i", "sine=440:d=25", "-ar", "48000")
    calls = []
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work", on_part=lambda i, n: calls.append((i, n)))
    assert calls == [(1, 3), (2, 3), (3, 3)]
    assert wav_duration(fake_tools, out) == pytest.approx(25.0, abs=0.02)


def test_arabic_reasons():
    assert arabic_reason(ToolMissing("ffmpeg")) == "البرنامج غير مكتمل، أعد التثبيت"
    assert arabic_reason(ToolFailed("ffmpeg", 1, "Error: No space left on device")) == "المساحة على القرص لا تكفي"
    assert arabic_reason(OSError(28, "No space left on device")) == "المساحة على القرص لا تكفي"
    assert arabic_reason(ToolFailed("deep-filter", 101, "panic")) == "تعذّرت المعالجة (deep-filter)"
    assert arabic_reason(ValueError("x")) == "خطأ غير متوقع"


# --- real deep-filter (GitHub CI only: AUDIOCLEAN_DEEP_FILTER points at it) ---

@pytest.fixture
def real_tools(ffmpeg_tools):
    path = os.environ.get("AUDIOCLEAN_DEEP_FILTER")
    if not path:
        pytest.skip("AUDIOCLEAN_DEEP_FILTER not set")
    return Tools(ffmpeg_tools.ffmpeg, ffmpeg_tools.ffprobe, Path(path))


SPEECH_URL = "https://raw.githubusercontent.com/Rikorose/DeepFilterNet/v0.5.6/assets/clean_freesound_33711.wav"
SPEECH_SHA256 = "2d885e9f45c0f9381aee09a397ecd160aff1875ffb75ebe2217d21c3511b0d5d"


@pytest.fixture(scope="session")
def speech(tmp_path_factory):
    """10.6 s of clean speech from DeepFilterNet's test assets (freesound 33711, CC BY-NC 3.0):
    downloaded for testing only, never bundled."""
    import hashlib
    import urllib.request

    path = tmp_path_factory.mktemp("speech") / "clean.wav"
    try:
        urllib.request.urlretrieve(SPEECH_URL, path)
    except OSError as exc:
        pytest.skip(f"speech sample not reachable: {exc}")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == SPEECH_SHA256
    return path


def noisy_speech(tools, speech, out):
    """The speech plus steady pink noise (like an air conditioner), mixed sample-aligned."""
    return make(tools, out, "-i", speech, "-f", "lavfi", "-i", "anoisesrc=c=pink:a=0.12:r=48000:d=10.6",
                "-filter_complex", "[0][1]amix=2:duration=first:normalize=0", "-c:a", "pcm_s16le")


def improvement(tools, speech, noisy, out) -> float:
    gain = si_snr(tools, speech, out) - si_snr(tools, speech, noisy)
    print(f"SI-SNR in={si_snr(tools, speech, noisy):.1f} dB out={si_snr(tools, speech, out):.1f} dB gain={gain:.1f}")
    print("noisy:", alignment_report(tools, speech, noisy))
    print("out:  ", alignment_report(tools, speech, out))
    return gain


@pytest.mark.deepfilter
def test_real_noise_drops(real_tools, speech, tmp_path):
    noisy = noisy_speech(real_tools, speech, tmp_path / "n.wav")
    out = clean_file(noisy, Level.NORMAL, real_tools, tmp_path / "work")
    assert improvement(real_tools, speech, noisy, out) >= 6


@pytest.mark.deepfilter
def test_real_light_removes_less(real_tools, speech, tmp_path):
    noisy = noisy_speech(real_tools, speech, tmp_path / "n.wav")
    normal = clean_file(noisy, Level.NORMAL, real_tools, tmp_path / "w1")
    light = clean_file(noisy, Level.LIGHT, real_tools, tmp_path / "w2")
    light_gain = improvement(real_tools, speech, noisy, light)
    assert 2 <= light_gain <= improvement(real_tools, speech, noisy, normal)


def peak_time(tools, path) -> float:
    wav = path.with_suffix(".peak.wav")
    make(tools, wav, "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le")
    with wave.open(str(wav)) as w:
        samples = array.array("h", w.readframes(w.getnframes()))
    best = max(range(len(samples)), key=lambda i: abs(samples[i]))
    return best / 48000


@pytest.mark.deepfilter
def test_real_sync_kept(real_tools, tmp_path):
    src = video(real_tools, tmp_path / "c.mp4", seconds=10,
                audio="aevalsrc='0.9*between(t,5,5.002)+0.01*(random(0)-0.5)':d=10:s=48000")
    out = clean_file(src, Level.NORMAL, real_tools, tmp_path / "work")
    assert peak_time(real_tools, out) == pytest.approx(peak_time(real_tools, src), abs=0.001)
