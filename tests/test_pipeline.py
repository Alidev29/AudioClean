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
from audioclean.tools import ToolFailed, ToolMissing, Tools, run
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
    assert out == tmp_path / "x_clean_عادي.mp3"
    assert wav_duration(fake_tools, out) == pytest.approx(wav_duration(fake_tools, src), abs=0.05)
    assert src.read_bytes() == before
    assert probe(fake_tools, out).sample_rate == 44100
    assert not (tmp_path / "work").exists()


def test_arabic_name_with_spaces(fake_tools, tmp_path):
    folder = tmp_path / "ملفات صوت"
    folder.mkdir()
    src = video(fake_tools, folder / "مقابلة 1.mp4")
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert out == folder / "مقابلة 1_clean_عادي.mp4" and out.exists()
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


def test_parts_join_without_shifting_the_audio(fake_tools, tmp_path, monkeypatch):
    """Each cleaned part comes back a little short; the join must not pull later audio earlier."""
    from tests.audio import si_snr as score

    src = make(fake_tools, tmp_path / "n.wav", "-f", "lavfi", "-i", "anoisesrc=c=white:a=0.2:d=25:r=48000",
               "-c:a", "pcm_s16le")
    whole = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "w1").rename(tmp_path / "whole.wav")
    monkeypatch.setattr(pipeline, "CHUNK_SECONDS", 10.0)
    parts = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "w2")
    assert score(fake_tools, whole, parts, 20, 24) > 30  # after the second join: same samples, same time


def test_level_name_in_output(fake_tools, tmp_path):
    src = make(fake_tools, tmp_path / "x.mp3", "-f", "lavfi", "-i", "sine=440:d=1")
    assert clean_file(src, Level.STRONG, fake_tools, tmp_path / "w").name == "x_clean_قوي.mp3"


def test_deep_filter_runs_once_at_full_strength_then_bands_are_mixed(fake_tools, tmp_path, monkeypatch):
    log = tmp_path / "df-args.txt"
    monkeypatch.setenv("FAKE_DF_LOG", str(log))
    src = make(fake_tools, tmp_path / "x.wav", "-f", "lavfi", "-i", "anoisesrc=c=pink:a=0.3:d=3:r=48000")
    seen = []
    real_run = pipeline.run
    monkeypatch.setattr(pipeline, "run", lambda cmd: seen.append(cmd) or real_run(cmd))
    out = clean_file(src, Level.LIGHT, fake_tools, tmp_path / "w")
    assert log.read_text().split() == ["-D", "-a", "100", "-o"]
    assert any("acrossover=split=4000" in " ".join(map(str, c)) for c in seen)
    # the fake removes nothing, so mixing gives back exactly the input
    from tests.audio import si_snr as score
    assert score(fake_tools, src, out, 0.2, 2.8) > 30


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
        if os.environ.get("CI"):  # in GitHub CI these quality checks must run, not vanish
            raise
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


@pytest.mark.deepfilter
def test_real_no_seam_between_parts(real_tools, speech, tmp_path, monkeypatch):
    """Each part starts deep-filter afresh; the crossfade must hide that. Cleaned in 20 s parts,
    the result around each join must match the same file cleaned in one go."""
    long_speech = make(real_tools, tmp_path / "long.wav", "-stream_loop", "5", "-i", speech, "-c:a", "pcm_s16le")
    noisy = make(real_tools, tmp_path / "n.wav", "-i", long_speech, "-f", "lavfi",
                 "-i", "anoisesrc=c=pink:a=0.12:r=48000:d=64",
                 "-filter_complex", "[0][1]amix=2:duration=first:normalize=0", "-c:a", "pcm_s16le")
    whole = clean_file(noisy, Level.NORMAL, real_tools, tmp_path / "w1")
    whole = whole.rename(tmp_path / "whole.wav")
    monkeypatch.setattr(pipeline, "CHUNK_SECONDS", 20.0)
    parts = clean_file(noisy, Level.NORMAL, real_tools, tmp_path / "w2")
    for seam in (20, 40, 60):
        near = si_snr(real_tools, whole, parts, seam - 1.5, seam + 1.5)
        print(f"seam at {seam} s: parts vs whole {near:.1f} dB")
        assert near >= 10


@pytest.mark.deepfilter
def test_real_attenuation_limit_is_a_mix(real_tools, speech, tmp_path):
    """bands.py relies on this: deep-filter -a 18 == (1-g)*(-a 100) + g*noisy, g = 10^(-18/20)."""
    noisy = noisy_speech(real_tools, speech, tmp_path / "n.wav")
    for name, args in (("full", ["-a", "100"]), ("lim", ["-a", "18"])):
        run([real_tools.deep_filter, "-D", *args, "-o", tmp_path / name, noisy])
    g = 10 ** (-18 / 20)
    mixed = make(real_tools, tmp_path / "mixed.wav", "-i", tmp_path / "full" / "n.wav", "-i", noisy,
                 "-filter_complex", f"[0][1]amix=inputs=2:weights={1 - g:.6f} {g:.6f}:normalize=0:duration=first",
                 "-c:a", "pcm_f32le")
    score = si_snr(real_tools, tmp_path / "lim" / "n.wav", mixed)
    print(f"-a 18 vs computed mix: {score:.1f} dB")
    assert score > 30


def peak_time(tools, path) -> float:
    wav = path.with_suffix(".peak.wav")
    make(tools, wav, "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le")
    with wave.open(str(wav)) as w:
        samples = array.array("h", w.readframes(w.getnframes()))
    best = max(range(len(samples)), key=lambda i: abs(samples[i]))
    return best / 48000


@pytest.mark.deepfilter
def test_real_sync_kept(real_tools, speech, tmp_path):
    """Voice in a video stays in time with the picture. SI-SNR against the clean speech collapses
    if the cleaned voice is off by even a millisecond, so a clear gain proves the timing.
    (A lone click is no use here: deep-filter removes clicks as noise.)"""
    noisy = noisy_speech(real_tools, speech, tmp_path / "n.wav")
    src = make(real_tools, tmp_path / "v.mp4", "-f", "lavfi", "-i", "testsrc=d=10.6:s=160x120:r=25", "-i", noisy,
               "-c:v", "mpeg4", "-c:a", "aac", "-b:a", "256k", "-shortest")
    out = clean_file(src, Level.NORMAL, real_tools, tmp_path / "work")
    assert improvement(real_tools, speech, src, out) >= 6


# --- container timestamps and durations can't be trusted (found in review) ---

def click_time(tools, path) -> float:
    """Time of the loudest sample on the file's own timeline (audio start offset included)."""
    out = subprocess.run([tools.ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries",
                          "stream=start_time", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    start = float(out.strip() or 0)
    return start + peak_time(tools, path)


def clicky_video(tools, tmp_path):
    """10 s video; audio is silent except one click at 4.5 s."""
    return make(tools, tmp_path / "v.mp4", "-f", "lavfi", "-i", "testsrc=d=10:s=160x120:r=10",
                "-f", "lavfi", "-i", "aevalsrc='0.9*between(t,4.5,4.502)':d=9.5:s=48000",
                "-map", "0:v", "-map", "1:a", "-c:v", "mpeg4", "-c:a", "aac")


def test_sync_kept_when_video_starts_after_audio(fake_tools, tmp_path):
    v = clicky_video(fake_tools, tmp_path)
    src = make(fake_tools, tmp_path / "vlate.mp4", "-itsoffset", "0.5", "-i", v, "-i", v,
               "-map", "0:v", "-map", "1:a", "-c", "copy")
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert click_time(fake_tools, out) == pytest.approx(click_time(fake_tools, src), abs=0.01)


def test_sync_kept_when_audio_starts_after_video(fake_tools, tmp_path):
    v = clicky_video(fake_tools, tmp_path)
    src = make(fake_tools, tmp_path / "alate.mp4", "-i", v, "-itsoffset", "0.5", "-i", v,
               "-map", "0:v", "-map", "1:a", "-c", "copy")
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert click_time(fake_tools, out) == pytest.approx(click_time(fake_tools, src), abs=0.01)


def audio_length(tools, path) -> float:
    """Real length of the first audio track, read from its packets (not the container's guess)."""
    out = subprocess.run([tools.ffmpeg, "-v", "error", "-i", path, "-map", "0:a:0", "-c", "copy", "-f", "null", "-",
                          "-progress", "pipe:1"], capture_output=True, text=True, check=True).stdout
    return int([line for line in out.splitlines() if line.startswith("out_time_us=")][-1].split("=")[1]) / 1e6


def test_raw_aac_with_wrong_duration_is_not_cut(fake_tools, tmp_path):
    # loud first 20 s then 40 s of silence: the ADTS duration estimate says about 22 s
    src = make(fake_tools, tmp_path / "raw.aac", "-f", "lavfi", "-i", "anoisesrc=a=0.3:r=44100:d=20",
               "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=40",
               "-filter_complex", "[0][1]concat=n=2:v=0:a=1", "-c:a", "aac")
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert audio_length(fake_tools, out) == pytest.approx(60, abs=0.1)


def test_vbr_mp3_without_header_keeps_its_length(fake_tools, tmp_path):
    # quiet start then loud: without a Xing header the length is guessed from the first frames
    src = make(fake_tools, tmp_path / "vbr.mp3", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=20",
               "-f", "lavfi", "-i", "anoisesrc=a=0.3:r=44100:d=40",
               "-filter_complex", "[0][1]concat=n=2:v=0:a=1", "-c:a", "libmp3lame", "-q:a", "2", "-write_xing", "0")
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert audio_length(fake_tools, out) == pytest.approx(60, abs=0.2)


def test_webm_without_duration_keeps_its_audio(fake_tools, tmp_path):
    src = tmp_path / "nodur.webm"
    with open(src, "wb") as f:  # written to a pipe, like browser recordings: no duration in the file
        subprocess.run([fake_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=d=5:s=160x120:r=10",
                        "-f", "lavfi", "-i", "sine=440:d=5", "-c:v", "libvpx", "-c:a", "libopus", "-f", "webm",
                        "pipe:1"], stdout=f, check=True)
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert audio_length(fake_tools, out) == pytest.approx(5, abs=0.1)


# --- saving next to the original (found in review) ---

def test_cannot_write_fails_before_the_long_work(fake_tools, tmp_path, monkeypatch):
    src = make(fake_tools, tmp_path / "x.wav", "-f", "lavfi", "-i", "sine=440:d=2")

    def read_only(path):
        raise PermissionError(13, "Access is denied", str(path))

    monkeypatch.setattr(pipeline, "_reserve", read_only)
    with pytest.raises(pipeline.CannotWrite) as err:
        clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert arabic_reason(err.value) == "لا يمكن الحفظ في هذا المجلد"
    assert not (tmp_path / "work").exists()  # nothing was cleaned first


def test_partial_file_is_reserved_before_cleaning(fake_tools, tmp_path, monkeypatch):
    src = make(fake_tools, tmp_path / "x.wav", "-f", "lavfi", "-i", "sine=440:d=2")
    seen = []
    real_run = pipeline.run

    def spy(cmd):
        if cmd[0] == fake_tools.deep_filter:
            seen.append(sorted(p.name for p in tmp_path.iterdir()))
        return real_run(cmd)

    monkeypatch.setattr(pipeline, "run", spy)
    clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert "~x_clean_عادي.partial.wav" in seen[0]


def test_rename_retries_while_the_file_is_held(fake_tools, tmp_path, monkeypatch):
    """OneDrive or antivirus often holds a fresh file for a moment."""
    src = make(fake_tools, tmp_path / "x.wav", "-f", "lavfi", "-i", "sine=440:d=2")
    real_replace, calls = os.replace, []

    def busy_once(a, b):
        calls.append(a)
        if len(calls) == 1:
            raise PermissionError(32, "being used by another process")
        real_replace(a, b)

    monkeypatch.setattr(os, "replace", busy_once)
    monkeypatch.setattr("audioclean.jobqueue.RETRY_DELAY", 0)
    out = clean_file(src, Level.NORMAL, fake_tools, tmp_path / "work")
    assert out.exists() and len(calls) == 2


def test_remove_partials_after_an_interrupted_job(tmp_path):
    src = tmp_path / "x.mp4"
    src.write_bytes(b"v")
    for name in ("~x_clean.partial.mp4", "~x_clean (2).partial.mp4", "x_clean.mp4", "~y_clean.partial.mp4"):
        (tmp_path / name).write_bytes(b"p")
    pipeline.remove_partials(src)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x.mp4", "x_clean.mp4", "~y_clean.partial.mp4"]
