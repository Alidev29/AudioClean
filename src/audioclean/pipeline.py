"""Clean one file: probe → cut into parts → deep-filter each → give noise back per band → join →
measure → encode."""

import errno
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from audioclean.bands import mix_command
from audioclean.chunks import extract_command, join_command, plan_chunks
from audioclean.denoise import denoise_command
from audioclean.encode import encode_command
from audioclean.formats import output_format, output_path_for
from audioclean.jobqueue import _replace
from audioclean.levels import CHUNK_SECONDS, OVERLAP_SECONDS, SHORT_NAMES, Level
from audioclean.loudness import gain_db, measure_command, parse_measured
from audioclean.probe import NoAudio, measure_audio_length, probe, wav_seconds
from audioclean.tools import ToolFailed, ToolMissing, Tools, run


def clean_file(src: Path, level: Level, tools: Tools, work_dir: Path,
               on_part: Callable[[int, int], None] = lambda i, n: None) -> Path:
    """Write the cleaned copy next to src and return its path. The original is never touched."""
    tag = SHORT_NAMES[level]
    info = probe(tools, src)  # raises NoAudio when there is nothing to clean
    # the real audio length, not the container's guess (used for the parts and the final length)
    info = replace(info, duration=measure_audio_length(tools, src, info.audio_stream))
    fmt = output_format(src.suffix, info.audio_codec)
    # written under a temporary name first, so a failure never leaves a half-written "_clean" file
    first_choice = output_path_for(src, fmt.ext, tag)
    partial = first_choice.with_name(f"~{first_choice.stem}.partial{first_choice.suffix}")
    try:
        try:
            _reserve(partial)  # fail now, not after minutes of work, if the folder can't be written
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                raise
            raise CannotWrite() from exc
        work_dir.mkdir(parents=True, exist_ok=True)
        cleaned_dir = work_dir / "cleaned"
        chunks = plan_chunks(info.duration, CHUNK_SECONDS, OVERLAP_SECONDS)
        cleaned, lengths = [], []
        for i, chunk in enumerate(chunks, start=1):
            on_part(i, len(chunks))
            part = work_dir / f"part{i:03d}.wav"
            run(extract_command(tools, src, info, chunk, part, last=i == len(chunks)))
            lengths.append(wav_seconds(part))
            run(denoise_command(tools, part, cleaned_dir, level))
            # give part of the removed noise back, gently above 4 kHz (where "س" is)
            mixed = work_dir / f"mixed{i:03d}.wav"
            run(mix_command(tools, part, cleaned_dir / part.name, lengths[-1], level, mixed))
            part.unlink()  # the extracted part is no longer needed (mixed parts wait for the join)
            (cleaned_dir / part.name).unlink()
            cleaned.append(mixed)
        # exact length: the output gets exactly as much audio as was read (overlaps counted once)
        info = replace(info, duration=sum(lengths) - (len(lengths) - 1) * OVERLAP_SECONDS)
        joined = work_dir / "joined.wav"
        run(join_command(tools, cleaned, lengths, OVERLAP_SECONDS, joined))
        gain = gain_db(parse_measured(run(measure_command(tools, joined))))

        run(encode_command(tools, src, info, joined, gain, fmt, partial))
        out = output_path_for(src, fmt.ext, tag)  # checked again: never replace a file made meanwhile
        _replace(partial, out)  # retries while OneDrive/antivirus holds the fresh file
        partial = None
        return out
    finally:
        if partial is not None:
            partial.unlink(missing_ok=True)
        shutil.rmtree(work_dir, ignore_errors=True)


class CannotWrite(Exception):
    """The folder next to the original can't be written (read-only, or blocked by Windows security)."""


def _reserve(path: Path) -> None:
    open(path, "wb").close()


def remove_partials(src: Path) -> None:
    """Delete half-written outputs of src left by a job that was killed (update, logoff, power loss)."""
    for f in src.parent.iterdir():
        if f.name.startswith(f"~{src.stem}_clean") and ".partial" in f.name:
            f.unlink(missing_ok=True)


NO_SPACE = ("No space left", "There is not enough space")


def arabic_reason(exc: BaseException) -> str:
    """Short Arabic text for the toast."""
    if isinstance(exc, NoAudio):
        return "لا يوجد صوت في الملف"
    if isinstance(exc, CannotWrite):
        return "لا يمكن الحفظ في هذا المجلد"
    if isinstance(exc, ToolMissing):
        return "البرنامج غير مكتمل، أعد التثبيت"
    if isinstance(exc, ToolFailed) and any(s in exc.tail for s in NO_SPACE):
        return "المساحة على القرص لا تكفي"
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "المساحة على القرص لا تكفي"
    if isinstance(exc, ToolFailed):
        return f"تعذّرت المعالجة ({exc.tool})"
    return "خطأ غير متوقع"
