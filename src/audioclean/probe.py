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
