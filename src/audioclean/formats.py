"""Which files we accept, and how each one is written back."""

from dataclasses import dataclass
from pathlib import Path

AUDIO_EXTS = frozenset({".wav", ".flac", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".amr"})
VIDEO_EXTS = frozenset({".mp4", ".mov", ".m4v", ".mkv", ".3gp", ".webm"})
SUPPORTED_EXTS = AUDIO_EXTS | VIDEO_EXTS

AAC = ["-c:a", "aac", "-b:a", "192k"]
FASTSTART = ["-movflags", "+faststart"]  # MP4-family files start playing before fully loaded
OPUS = ["-c:a", "libopus", "-b:a", "128k"]
WAV_CODECS = {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le"}


@dataclass(frozen=True)
class OutputFormat:
    ext: str
    audio_args: list[str]
    is_video: bool


def output_format(src_ext: str, src_audio_codec: str) -> OutputFormat:
    ext = src_ext.lower()
    if ext in VIDEO_EXTS:
        if ext == ".webm":
            return OutputFormat(ext, OPUS, True)
        if ext == ".mkv":
            return OutputFormat(ext, AAC, True)
        return OutputFormat(ext, AAC + FASTSTART, True)
    if ext == ".wav":
        codec = src_audio_codec if src_audio_codec in WAV_CODECS else "pcm_s16le"
        return OutputFormat(".wav", ["-c:a", codec], False)
    if ext == ".flac":
        return OutputFormat(".flac", ["-c:a", "flac"], False)
    if ext == ".mp3":
        return OutputFormat(".mp3", ["-c:a", "libmp3lame", "-q:a", "0"], False)
    if ext == ".ogg":
        return OutputFormat(".ogg", ["-c:a", "libvorbis", "-q:a", "6"], False)
    if ext == ".opus":
        return OutputFormat(".opus", OPUS, False)
    # .m4a, .aac, and formats with no good encoder (.wma, .amr) become M4A
    return OutputFormat(".m4a", AAC + FASTSTART, False)


def output_path_for(src: Path, out_ext: str, tag: str) -> Path:
    """<stem>_clean_<tag><ext> next to src (tag = the level, e.g. خفيف); "(2)", "(3)"... if taken.
    Never an existing file."""
    base = f"{src.stem}_clean_{tag}"
    candidate = src.with_name(f"{base}{out_ext}")
    n = 2
    while candidate.exists():
        candidate = src.with_name(f"{base} ({n}){out_ext}")
        n += 1
    return candidate
