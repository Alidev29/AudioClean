import os
import subprocess

import pytest

from audioclean import cli, notify


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIOCLEAN_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(cli.paths, "PORTABLE_SCRIPT", None)
    toasts = []
    monkeypatch.setattr(notify, "notify", lambda title, message, tag=None: toasts.append((message, tag)))
    return tmp_path, toasts


def test_cli_rejects_unsupported(env):
    tmp, toasts = env
    (tmp / "notes.txt").write_text("x")
    assert cli.main([str(tmp / "notes.txt")]) == 1
    assert any("نوع غير مدعوم" in m or "notes.txt" in m for m, _ in toasts)


def test_missing_file_is_reported(env):
    tmp, toasts = env
    assert cli.main([str(tmp / "nothing.mp3")]) == 1
    assert any("تعذّرت معالجة 1" in m for m, _ in toasts)


def test_no_arguments_is_usage_error(env):
    assert cli.main([]) == 2


def test_unknown_level_is_usage_error(env):
    tmp, _ = env
    assert cli.main(["--level", "max", str(tmp / "a.mp3")]) == 2


def _tools_dir(tmp, fake_tools):
    folder = tmp / "tools"
    folder.mkdir()
    for name, target in (("ffmpeg", fake_tools.ffmpeg), ("ffprobe", fake_tools.ffprobe),
                         ("deep-filter", fake_tools.deep_filter)):
        os.symlink(target, folder / name)
    return folder


@pytest.mark.ffmpeg
def test_cli_processes_with_fake_tools(env, fake_tools, monkeypatch):
    tmp, toasts = env
    monkeypatch.setenv("AUDIOCLEAN_TOOLS", str(_tools_dir(tmp, fake_tools)))
    monkeypatch.delenv("AUDIOCLEAN_DEEP_FILTER", raising=False)
    src = tmp / "تسجيل.mp3"
    subprocess.run([fake_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=440:d=2", src], check=True)
    assert cli.main(["--level", "light", str(src)]) == 0
    assert (tmp / "تسجيل_clean_خفيف.mp3").exists()
    assert toasts[0] == ("جارٍ التنظيف…", "progress")
    assert toasts[-1] == ("تم: تسجيل_clean_خفيف.mp3", None)
    assert not list((tmp / "home" / "tmp").glob("*"))  # temp files removed


@pytest.mark.ffmpeg
def test_part_toasts_share_tag(env, fake_tools, monkeypatch):
    tmp, toasts = env
    monkeypatch.setenv("AUDIOCLEAN_TOOLS", str(_tools_dir(tmp, fake_tools)))
    monkeypatch.delenv("AUDIOCLEAN_DEEP_FILTER", raising=False)
    monkeypatch.setattr(cli.pipeline, "CHUNK_SECONDS", 10.0)
    src = tmp / "long.wav"
    subprocess.run([fake_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=440:d=25", src], check=True)
    assert cli.main([str(src)]) == 0
    parts = [(m, t) for m, t in toasts if "جزء" in m]
    assert parts == [(f"جارٍ التنظيف… (جزء {i} من 3)", "progress") for i in (1, 2, 3)]


@pytest.mark.ffmpeg
def test_failure_reason_is_arabic(env, fake_tools, monkeypatch):
    tmp, toasts = env
    monkeypatch.setenv("AUDIOCLEAN_TOOLS", str(_tools_dir(tmp, fake_tools)))
    monkeypatch.delenv("AUDIOCLEAN_DEEP_FILTER", raising=False)
    src = tmp / "silent.mp4"
    subprocess.run([fake_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=d=1:s=64x64", "-c:v", "mpeg4",
                    src], check=True)
    assert cli.main([str(src)]) == 1
    assert ("تعذّرت معالجة 1: silent.mp4 (لا يوجد صوت في الملف)", None) in toasts


@pytest.mark.ffmpeg
def test_worker_clears_temp_left_by_a_killed_job(env, fake_tools, monkeypatch):
    """A job killed mid-way (update, logoff, power loss) leaves GBs of temp files and a partial output."""
    import json

    tmp, toasts = env
    monkeypatch.setenv("AUDIOCLEAN_TOOLS", str(_tools_dir(tmp, fake_tools)))
    monkeypatch.delenv("AUDIOCLEAN_DEEP_FILTER", raising=False)
    home = tmp / "home"
    (home / "tmp" / "deadbeef").mkdir(parents=True)
    (home / "tmp" / "deadbeef" / "joined.wav").write_bytes(b"x" * 1000)
    killed = tmp / "old.mp4"
    killed.write_bytes(b"v")
    (tmp / "~old_clean.partial.mp4").write_bytes(b"half")
    (home / "processing").mkdir()
    (home / "processing" / "1-1-0.json").write_text(json.dumps({"path": str(killed), "level": "normal"}))
    src = tmp / "new.wav"
    subprocess.run([fake_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=440:d=1", src], check=True)
    cli.main([str(src)])
    assert not (home / "tmp" / "deadbeef").exists()
    assert not (tmp / "~old_clean.partial.mp4").exists()
    assert (tmp / "new_clean_عادي.wav").exists()


@pytest.mark.ffmpeg
def test_compare_writes_five_versions(env, fake_tools, monkeypatch):
    tmp, toasts = env
    monkeypatch.setenv("AUDIOCLEAN_TOOLS", str(_tools_dir(tmp, fake_tools)))
    monkeypatch.delenv("AUDIOCLEAN_DEEP_FILTER", raising=False)
    src = tmp / "مطر.mp3"
    subprocess.run([fake_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=440:d=1", src], check=True)
    assert cli.main(["--level", "compare", str(src)]) == 0
    assert sorted(p.name for p in tmp.glob("مطر_clean_*")) == [f"مطر_clean_{i}.mp3" for i in range(1, 6)]
    progress = [m for m, t in toasts if t == "progress"]
    assert "مقارنة: نسخة 5 من 5" in progress
