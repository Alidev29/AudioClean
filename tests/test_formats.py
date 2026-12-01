import pytest

from audioclean.formats import AUDIO_EXTS, SUPPORTED_EXTS, VIDEO_EXTS, output_format, output_path_for

AAC = ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]


@pytest.mark.parametrize("ext,codec,out_ext,args", [
    (".wav", "pcm_s24le", ".wav", ["-c:a", "pcm_s24le"]),
    (".wav", "pcm_f32le", ".wav", ["-c:a", "pcm_f32le"]),
    (".flac", "flac", ".flac", ["-c:a", "flac"]),
    (".mp3", "mp3", ".mp3", ["-c:a", "libmp3lame", "-q:a", "0"]),
    (".m4a", "aac", ".m4a", AAC),
    (".aac", "aac", ".m4a", AAC),
    (".ogg", "vorbis", ".ogg", ["-c:a", "libvorbis", "-q:a", "6"]),
    (".opus", "opus", ".opus", ["-c:a", "libopus", "-b:a", "128k"]),
    (".wma", "wmav2", ".m4a", AAC),
    (".amr", "amr_nb", ".m4a", AAC),
    (".mp4", "aac", ".mp4", AAC),
    (".MOV", "aac", ".mov", AAC),
    (".mkv", "opus", ".mkv", ["-c:a", "aac", "-b:a", "192k"]),
    (".webm", "opus", ".webm", ["-c:a", "libopus", "-b:a", "128k"]),
])
def test_output_format(ext, codec, out_ext, args):
    fmt = output_format(ext, codec)
    assert fmt.ext == out_ext
    assert fmt.audio_args == args


def test_wav_unknown_codec_falls_back_to_s16():
    assert output_format(".wav", "pcm_u8").audio_args == ["-c:a", "pcm_s16le"]


def test_mov_mkv_3gp_m4v_are_video():
    for ext in (".mp4", ".mov", ".m4v", ".mkv", ".3gp", ".webm"):
        assert ext in VIDEO_EXTS and output_format(ext, "aac").is_video
    assert not output_format(".mp3", "mp3").is_video
    assert SUPPORTED_EXTS == AUDIO_EXTS | VIDEO_EXTS


def test_output_name_never_overwrites(tmp_path):
    src = tmp_path / "مقابلة 1.mp4"
    src.write_bytes(b"x")
    assert output_path_for(src, ".mp4", "خفيف").name == "مقابلة 1_clean_خفيف.mp4"
    (tmp_path / "مقابلة 1_clean_خفيف.mp4").write_bytes(b"x")
    assert output_path_for(src, ".mp4", "خفيف").name == "مقابلة 1_clean_خفيف (2).mp4"
    (tmp_path / "مقابلة 1_clean_خفيف (2).mp4").write_bytes(b"x")
    assert output_path_for(src, ".mp4", "خفيف").name == "مقابلة 1_clean_خفيف (3).mp4"
    assert output_path_for(src, ".mp4", "قوي").name == "مقابلة 1_clean_قوي.mp4"  # other levels unaffected


def test_output_ext_may_differ(tmp_path):
    assert output_path_for(tmp_path / "a.wma", ".m4a", "عادي").name == "a_clean_عادي.m4a"
