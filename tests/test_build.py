import hashlib
import importlib.util
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("build_portable", ROOT / "scripts" / "build_portable.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bp = _load()


def test_launcher_cmd_ascii_and_crlf():
    cmd = bp.LAUNCHER_CMD
    cmd.encode("ascii")
    assert "\r\n" in cmd and "\n" not in cmd.replace("\r\n", "")
    assert '"%~dp0python\\python.exe" "%~dp0app\\run.py" --setup' in cmd  # double-click: visible window
    assert 'start "" "%~dp0python\\pythonw.exe" "%~dp0app\\run.py" %*' in cmd  # dropped files: no window
    assert "AUDIOCLEAN_NO_PAUSE" in cmd


def test_verify_sha256_rejects_mismatch(tmp_path, monkeypatch):
    def fake_download(url, dest):
        Path(dest).write_bytes(b"tampered")

    monkeypatch.setattr(bp, "_download", fake_download)
    with pytest.raises(SystemExit):
        bp.fetch_pinned("https://example.invalid/x.zip", "0" * 64, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_fetch_pinned_uses_cache(tmp_path, monkeypatch):
    data = b"tool"
    (tmp_path / "x.exe").write_bytes(data)
    monkeypatch.setattr(bp, "_download", lambda url, dest: pytest.fail("should not download"))
    assert bp.fetch_pinned("https://example.invalid/x.exe", hashlib.sha256(data).hexdigest(), tmp_path) == tmp_path / "x.exe"


def test_extracts_only_needed_ffmpeg_files(tmp_path):
    z = tmp_path / "ff.zip"
    with zipfile.ZipFile(z, "w") as f:
        for name in ("bin/ffmpeg.exe", "bin/ffprobe.exe", "bin/ffplay.exe", "bin/avcodec-62.dll", "LICENSE.txt",
                     "doc/ffmpeg.html"):
            f.writestr(f"ffmpeg-x/{name}", b"data")
    tools, licenses = tmp_path / "tools", tmp_path / "licenses"
    bp.extract_ffmpeg(z, tools, licenses)
    assert sorted(p.name for p in tools.iterdir()) == ["avcodec-62.dll", "ffmpeg.exe", "ffprobe.exe"]
    assert (licenses / "ffmpeg-LICENSE.txt").read_bytes() == b"data"
    assert "8dca1586f4" in (licenses / "ffmpeg-source.txt").read_text(encoding="utf-8")


def test_pins_are_lgpl_and_full_sha256():
    assert "lgpl" in bp.FFMPEG[0] and "gpl-" not in bp.FFMPEG[0].replace("lgpl", "")
    for url, sha in (bp.FFMPEG, bp.DEEP_FILTER):
        assert url.startswith("https://github.com/") and len(sha) == 64


def test_system_dlls_used_by_ffmpeg_and_deep_filter_are_known():
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    from check_dlls import is_windows_dll

    assert is_windows_dll("AVRT.dll")  # ffmpeg's avutil/avdevice: Windows multimedia scheduler
    assert is_windows_dll("bcryptprimitives.dll")  # deep-filter (Rust): Windows random numbers
    assert not is_windows_dll("MSVCP140.dll")
