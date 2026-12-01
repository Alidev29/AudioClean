import json
import subprocess

import pytest

from audioclean.encode import encode_command
from audioclean.formats import output_format
from audioclean.probe import MediaInfo, probe
from audioclean.tools import Tools, run


def _cmd(tmp_path, info, ext):
    tools = Tools(tmp_path / "ffmpeg", tmp_path / "ffprobe", tmp_path / "df")
    fmt = output_format(ext, info.audio_codec)
    return [str(c) for c in encode_command(tools, tmp_path / f"in{ext}", info, tmp_path / "c.wav", 3.0, fmt,
                                           tmp_path / f"out{fmt.ext}")]


def test_video_copies_picture(tmp_path):
    cmd = _cmd(tmp_path, MediaInfo(10, True, 0, 48000, 2, "aac"), ".mp4")
    i = cmd.index("-c:v")
    assert cmd[i + 1] == "copy"
    assert "0:v?" in cmd and "1:a:0" in cmd
    assert "libx264" not in cmd


def test_audio_only_maps_cleaned_only(tmp_path):
    cmd = _cmd(tmp_path, MediaInfo(10, False, 0, 44100, 2, "mp3"), ".mp3")
    maps = [cmd[i + 1] for i, c in enumerate(cmd) if c == "-map"]
    assert maps == ["1:a:0"]
    assert "-map_metadata" in cmd and cmd[cmd.index("-map_metadata") + 1] == "0"


def test_keeps_rate_and_channels(tmp_path):
    cmd = _cmd(tmp_path, MediaInfo(10, False, 0, 44100, 2, "mp3"), ".mp3")
    assert "aresample=44100" in cmd[cmd.index("-af") + 1]
    assert cmd[cmd.index("-ac") + 1] == "2"


def test_mkv_copies_subtitles(tmp_path):
    cmd = _cmd(tmp_path, MediaInfo(10, True, 0, 48000, 2, "aac"), ".mkv")
    assert "0:s?" in cmd and cmd[cmd.index("-c:s") + 1] == "copy"
    assert "0:s?" not in _cmd(tmp_path, MediaInfo(10, True, 0, 48000, 2, "aac"), ".mp4")


def _streamhash(tools, path):
    return subprocess.run([tools.ffmpeg, "-v", "error", "-i", path, "-map", "0:v", "-c", "copy",
                           "-f", "streamhash", "-"], capture_output=True, text=True, check=True).stdout


def _make(tools, args, out):
    subprocess.run([tools.ffmpeg, "-v", "error", "-y", *args, out], check=True)


@pytest.mark.ffmpeg
def test_video_stream_bytes_unchanged(tmp_path, ffmpeg_tools):
    src = tmp_path / "v.mp4"
    _make(ffmpeg_tools, ["-f", "lavfi", "-i", "testsrc=d=3:s=160x120:r=10", "-f", "lavfi", "-i", "sine=440:d=3",
                         "-ac", "2", "-c:v", "mpeg4", "-c:a", "aac", "-shortest"], src)
    wav = tmp_path / "c.wav"
    _make(ffmpeg_tools, ["-f", "lavfi", "-i", "sine=300:d=3", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le"], wav)
    info = probe(ffmpeg_tools, src)
    out = tmp_path / "o.mp4"
    run(encode_command(ffmpeg_tools, src, info, wav, 2.0, output_format(".mp4", info.audio_codec), out))
    assert _streamhash(ffmpeg_tools, src) == _streamhash(ffmpeg_tools, out)
    got = probe(ffmpeg_tools, out)
    assert (got.audio_codec, got.channels, got.has_video) == ("aac", 2, True)


@pytest.mark.ffmpeg
def test_amr_8k_mono_to_m4a(tmp_path, ffmpeg_tools):
    encoders = subprocess.run([ffmpeg_tools.ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    src = tmp_path / "a.amr"
    if "libopencore_amrnb" in encoders:
        _make(ffmpeg_tools, ["-f", "lavfi", "-i", "sine=440:d=2", "-ar", "8000", "-ac", "1", "-c:a", "libopencore_amrnb",
                             "-b:a", "12.2k"], src)
    else:  # an 8 kHz mono WAV named .amr is enough: ffprobe reads the real content
        _make(ffmpeg_tools, ["-f", "lavfi", "-i", "sine=440:d=2", "-ar", "8000", "-ac", "1", "-f", "wav"], src)
    wav = tmp_path / "c.wav"
    _make(ffmpeg_tools, ["-f", "lavfi", "-i", "sine=300:d=2", "-ar", "8000", "-ac", "1", "-c:a", "pcm_s16le"], wav)
    info = probe(ffmpeg_tools, src)
    fmt = output_format(".amr", info.audio_codec)
    out = tmp_path / f"o{fmt.ext}"
    run(encode_command(ffmpeg_tools, src, info, wav, 0.0, fmt, out))
    got = probe(ffmpeg_tools, out)
    assert (out.suffix, got.sample_rate, got.channels, got.audio_codec) == (".m4a", 8000, 1, "aac")
