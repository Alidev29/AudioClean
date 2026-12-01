"""What is in a media file: duration, video or not, and the first audio track's format."""

import json
from dataclasses import dataclass
from pathlib import Path

from audioclean.tools import Tools, run


class NoAudio(Exception):
    pass


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    has_video: bool
    audio_stream: int | None  # index among audio streams (0 = first), used as 0:a:<n>
    sample_rate: int
    channels: int
    audio_codec: str


def parse_probe(text: str) -> MediaInfo:
    data = json.loads(text)
    streams = data.get("streams", [])
    # a cover picture inside an MP3/M4A is a "video" stream too, but not a real video
    videos = [s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    if not audios:
        raise NoAudio()
    first = audios[0]
    duration = data.get("format", {}).get("duration") or first.get("duration") or 0
    return MediaInfo(
        duration=float(duration),
        has_video=bool(videos),
        audio_stream=0,
        sample_rate=int(first.get("sample_rate", 48000)),
        channels=int(first.get("channels", 1)),
        audio_codec=first.get("codec_name", ""),
    )


def probe(tools: Tools, path: Path) -> MediaInfo:
    out = run([tools.ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", path], stdout=True)
    return parse_probe(out)


def measure_audio_length(tools: Tools, path: Path, audio_stream: int) -> float:
    """Where the first audio track really ends (to within one packet), on the file's timeline.

    Read from the packets (copied, not decoded: about a second per hour of audio), because the
    duration stored in many files is a guess or missing (raw AAC, VBR MP3, browser WebM, AMR).
    Used to plan the parts; the exact length comes from the extracted parts (wav_seconds).
    """
    out = run([tools.ffmpeg, "-v", "error", "-nostdin", "-i", path, "-map", f"0:a:{audio_stream}", "-c", "copy",
               "-f", "null", "-", "-progress", "pipe:1"], stdout=True)
    times = [line.split("=", 1)[1] for line in out.splitlines() if line.startswith("out_time_us=")]
    seconds = int(times[-1]) / 1e6 if times and times[-1].strip().lstrip("-").isdigit() else 0.0
    if seconds <= 0:
        raise NoAudio()
    return seconds


def wav_seconds(path: Path) -> float:
    """Exact length of a WAV file we wrote, from its header (fmt + data chunk sizes)."""
    data = Path(path).read_bytes()[:4096]
    pos, rate, frame, size = 12, 0, 0, None
    while pos + 8 <= len(data):
        cid, csize = data[pos:pos + 4], int.from_bytes(data[pos + 4:pos + 8], "little")
        if cid == b"fmt ":
            rate = int.from_bytes(data[pos + 12:pos + 16], "little")
            frame = int.from_bytes(data[pos + 20:pos + 22], "little")  # bytes per sample frame
        elif cid == b"data":
            size = min(csize, Path(path).stat().st_size - pos - 8)
            break
        pos += 8 + csize + (csize & 1)
    if not rate or not frame or size is None:
        raise ValueError(f"not a WAV file: {path}")
    return size // frame / rate
