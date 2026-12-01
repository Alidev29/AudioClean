"""The final ffmpeg call: cleaned audio (+ gain) into the original format, video copied as is."""

from pathlib import Path

from audioclean.formats import OutputFormat
from audioclean.loudness import audio_filter
from audioclean.probe import MediaInfo
from audioclean.tools import Tools


def encode_command(tools: Tools, src: Path, info: MediaInfo, cleaned_wav: Path, gain: float,
                   fmt: OutputFormat, out: Path) -> list:
    cmd: list = [tools.ffmpeg, "-v", "error", "-nostdin", "-y", "-i", src, "-i", cleaned_wav]
    if fmt.is_video:
        # 0:v? = the original picture (if any); "-c:v copy" passes it through byte for byte
        cmd += ["-map", "0:v?", "-map", "1:a:0"]
        if fmt.ext == ".mkv":
            cmd += ["-map", "0:s?", "-c:s", "copy"]  # only MKV can hold any subtitle type as is
        cmd += ["-c:v", "copy"]
    else:
        cmd += ["-map", "1:a:0"]
    cmd += ["-map_metadata", "0",  # title, date, etc. from the original
            "-af", audio_filter(gain, info.duration, info.sample_rate),
            "-ac", str(info.channels), *fmt.audio_args, out]
    return cmd
