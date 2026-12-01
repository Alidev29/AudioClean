import subprocess

import pytest

from audioclean.chunks import Chunk, extract_command, join_command, plan_chunks
from audioclean.probe import MediaInfo, wav_seconds
from audioclean.tools import run
from tests.audio import rms_db, wav_duration


def test_short_file_one_chunk():
    assert plan_chunks(30) == [Chunk(0, 30)]


def test_exactly_one_chunk_long():
    assert plan_chunks(600) == [Chunk(0, 600)]


def test_25_minutes():
    chunks = plan_chunks(1500)
    assert [c.start for c in chunks] == [0, 599, 1199]
    assert [c.length for c in chunks] == [600, 601, 301]


def test_tail_under_minute_merged():
    chunks = plan_chunks(1230)
    assert len(chunks) == 2
    assert chunks[-1].start + chunks[-1].length == pytest.approx(1230)


@pytest.mark.parametrize("duration", [0.5, 30, 600, 1230, 1500, 7200, 3601.37])
def test_total_after_crossfade_equals_duration(duration):
    chunks = plan_chunks(duration)
    total = sum(c.length for c in chunks) - (len(chunks) - 1) * 1.0
    assert total == pytest.approx(duration)


def test_extract_command_takes_first_audio_track(tmp_path):
    from audioclean.tools import Tools

    tools = Tools(tmp_path / "ffmpeg", tmp_path / "ffprobe", tmp_path / "df")
    info = MediaInfo(30, True, 0, 44100, 2, "aac")
    cmd = [str(c) for c in extract_command(tools, tmp_path / "in.mp4", info, Chunk(599, 601), tmp_path / "p.wav")]
    assert cmd[cmd.index("-ss") + 1] == "599" and cmd[cmd.index("-t") + 1] == "601"
    assert cmd[cmd.index("-map") + 1] == "0:a:0"
    assert "aresample=48000:async=1:first_pts=0" in cmd  # keeps the audio's start offset and fills gaps
    assert "pcm_f32le" in cmd and cmd[-1] == str(tmp_path / "p.wav")


def test_first_chunk_is_not_seeked_and_last_has_no_length(tmp_path):
    """-ss on an MP4 jumps to a video keyframe (drops early audio); the last part reads to the real end."""
    from audioclean.tools import Tools

    tools = Tools(tmp_path / "ffmpeg", tmp_path / "ffprobe", tmp_path / "df")
    info = MediaInfo(30, True, 0, 44100, 2, "aac")
    first = [str(c) for c in extract_command(tools, tmp_path / "in.mp4", info, Chunk(0, 600), tmp_path / "p.wav")]
    assert "-ss" not in first and first[first.index("-t") + 1] == "600"
    last = [str(c) for c in extract_command(tools, tmp_path / "in.mp4", info, Chunk(599, 31), tmp_path / "p.wav",
                                            last=True)]
    assert "-t" not in last and last[last.index("-ss") + 1] == "599"


def test_join_two_parts_uses_acrossfade(tmp_path):
    from audioclean.tools import Tools

    tools = Tools(tmp_path / "ffmpeg", tmp_path / "ffprobe", tmp_path / "df")
    cmd = [str(c) for c in join_command(tools, [tmp_path / "a.wav", tmp_path / "b.wav"], [600, 601], 1.0,
                                        tmp_path / "o.wav")]
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "acrossfade=d=1" in graph and "c1=tri" in graph and "c2=tri" in graph
    assert "[0:a]apad=whole_dur=600,atrim=end=600" in graph and "[1:a]apad=whole_dur=601,atrim=end=601" in graph


def test_join_one_part_only_restores_its_length(tmp_path):
    from audioclean.tools import Tools

    tools = Tools(tmp_path / "ffmpeg", tmp_path / "ffprobe", tmp_path / "df")
    cmd = [str(c) for c in join_command(tools, [tmp_path / "a.wav"], [12.5], 1.0, tmp_path / "o.wav")]
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert graph == "[0:a]apad=whole_dur=12.5,atrim=end=12.5[p0]" and "acrossfade" not in graph


@pytest.mark.ffmpeg
def test_extract_and_join_roundtrip(tmp_path, ffmpeg_tools):
    src = tmp_path / "s.wav"
    subprocess.run([ffmpeg_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=440:d=25",
                    "-ar", "48000", src], check=True)
    info = MediaInfo(25.0, False, 0, 48000, 1, "pcm_s16le")
    parts, lengths = [], []
    chunks = plan_chunks(25.0, size=10, overlap=1)
    for i, chunk in enumerate(chunks):
        part = tmp_path / f"p{i}.wav"
        run(extract_command(ffmpeg_tools, src, info, chunk, part, last=i == len(chunks) - 1))
        parts.append(part)
        lengths.append(wav_seconds(part))
    assert len(parts) == 3
    joined = tmp_path / "j.wav"
    run(join_command(ffmpeg_tools, parts, lengths, 1.0, joined))
    assert wav_duration(ffmpeg_tools, joined) == pytest.approx(25.0, abs=0.02)
    whole = rms_db(ffmpeg_tools, joined, 2, 8)
    for seam in (10, 20):  # loudness around each join matches the rest (no dip or bump)
        assert rms_db(ffmpeg_tools, joined, seam - 1, seam + 1) == pytest.approx(whole, abs=1.0)
