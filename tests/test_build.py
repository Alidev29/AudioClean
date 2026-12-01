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


def test_every_bundled_python_package_is_pinned_with_a_hash():
    """The zip the release workflow builds later must contain exactly what was tested."""
    for name in ("requirements-windows.txt", "requirements-vc-runtime.txt"):
        lines = [l for l in (ROOT / "packaging" / name).read_text().splitlines() if l and not l.startswith("#")]
        assert lines
        for line in lines:
            assert "==" in line and "--hash=sha256:" in line, line


def test_python_package_is_checked_against_its_hash(tmp_path, monkeypatch):
    calls = []

    def fake_fetch(url, sha, cache):
        calls.append((url, sha))
        raise SystemExit("stop")

    monkeypatch.setattr(bp, "fetch_pinned", fake_fetch)
    with pytest.raises(SystemExit):
        bp.fetch_python(tmp_path / "python", tmp_path)
    assert calls == [(bp.NUGET_URL, bp.PYTHON_SHA256)] and len(bp.PYTHON_SHA256) == 64


def test_wheels_are_installed_with_require_hashes(tmp_path, monkeypatch):
    cmds = []
    monkeypatch.setattr(bp.subprocess, "run", lambda cmd, check: cmds.append(cmd))
    monkeypatch.setattr(bp.shutil, "copytree", lambda *a, **k: None)
    (tmp_path / "app").mkdir()
    bp.install_app(tmp_path / "app")
    assert "--require-hashes" in cmds[0] and "--no-deps" in cmds[0]
    assert str(ROOT / "packaging" / "requirements-windows.txt") in cmds[0]
