"""Cut long files into overlapping parts and join the cleaned parts back.

deep-filter loads a whole file into memory, so a 1-hour file in one go could need
several GB. Parts of CHUNK_SECONDS keep memory small; each part starts OVERLAP_SECONDS
early, and the join crossfades over that overlap, so the result has the original length
and no audible seam.
"""

import math
from dataclasses import dataclass
from pathlib import Path

from audioclean.levels import CHUNK_SECONDS, OVERLAP_SECONDS
from audioclean.probe import MediaInfo
from audioclean.tools import Tools



@dataclass(frozen=True)
class Chunk:
    start: float
    length: float


def plan_chunks(duration: float, size: float = CHUNK_SECONDS, overlap: float = OVERLAP_SECONDS) -> list[Chunk]:
    n = max(1, math.ceil(duration / size - 1e-9))
    min_tail = size / 10  # a last part shorter than this (60 s for 10-minute parts) joins the one before
    if n > 1 and duration - (n - 1) * size < min_tail:
        n -= 1
    chunks = []
    for i in range(n):
        start = i * size - (overlap if i else 0)
        end = duration if i == n - 1 else (i + 1) * size
        chunks.append(Chunk(start, end - start))
    return chunks


def _num(x: float) -> str:
    return f"{x:.6f}".rstrip("0").rstrip(".")


def extract_command(tools: Tools, src: Path, info: MediaInfo, chunk: Chunk, out_wav: Path,
                    last: bool = False) -> list:
    """One part of the first audio track as 48 kHz 32-bit float WAV (what deep-filter works at)."""
    cmd: list = [tools.ffmpeg, "-v", "error", "-nostdin", "-y"]
    if chunk.start > 0:  # no -ss for the first part: on MP4 it jumps to a video keyframe and drops early audio
        cmd += ["-ss", _num(chunk.start)]
    if not last:  # the last part reads to the real end (the container's duration can be wrong)
        cmd += ["-t", _num(chunk.length)]
    return cmd + [
        "-i", src, "-map", f"0:a:{info.audio_stream}", "-vn",
        # async/first_pts: audio that starts after the video gets leading silence, so it stays in sync;
        # gaps in phone recordings are filled the same way
        "-af", "aresample=48000:async=1:first_pts=0", "-c:a", "pcm_f32le", out_wav,
    ]


def join_command(tools: Tools, parts: list[Path], lengths: list[float], overlap: float, out_wav: Path) -> list:
    """Join cleaned parts with a crossfade over the overlap.

    deep-filter returns each part a little short (it cuts its own delay from the start, so the end
    comes up ~30 ms short): each part is first padded back to the length that went in, otherwise
    every join would pull the rest of the audio earlier.
    """
    cmd: list = [tools.ffmpeg, "-v", "error", "-nostdin", "-y"]
    for part in parts:
        cmd += ["-i", part]
    steps = []
    for i, length in enumerate(lengths):
        d = _num(length)
        steps.append(f"[{i}:a]apad=whole_dur={d},atrim=end={d}[p{i}]")
    # [p0][p1]acrossfade[j1]; [j1][p2]acrossfade[j2]; ... tri curves keep the level steady
    last = "[p0]"
    for i in range(1, len(parts)):
        steps.append(f"{last}[p{i}]acrossfade=d={_num(overlap)}:c1=tri:c2=tri[j{i}]")
        last = f"[j{i}]"
    return cmd + ["-filter_complex", ";".join(steps), "-map", last, "-c:a", "pcm_f32le", out_wav]
