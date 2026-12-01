"""Assemble the portable Windows package (runs on Linux or Windows; nothing downloaded is run).

    python scripts/build_portable.py --out DIR [--no-zip]

Result: DIR/AudioClean/ and DIR/AudioClean-portable.zip containing
    python/          Windows CPython 3.11 (official NuGet package) + Visual C++ runtime DLLs
    app/             audioclean + its Windows wheels, and run.py (the entry point)
    tools/           ffmpeg.exe, ffprobe.exe (+ their DLLs), deep-filter.exe
    licenses/        licences of everything bundled
    AudioClean.cmd   double-click to install; drop files on it to clean them
    README-ar.txt, LICENSE.txt
Downloads are cached in DIR/cache and checked against the SHA-256 values below.
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/ (check_dlls)

PYTHON_VERSION = "3.11.9"
NUGET_URL = f"https://api.nuget.org/v3-flatcontainer/python/{PYTHON_VERSION}/python.{PYTHON_VERSION}.nupkg"

PYTHON_SHA256 = "9283876d58c017e0e846f95b490da3bca0fc0a6ee1134b2870677cfb7eec3c67"

# Exact versions + hashes (a later build must contain exactly what was tested).
WINDOWS_REQUIREMENTS = ROOT / "packaging" / "requirements-windows.txt"
VC_RUNTIME_REQUIREMENT = ROOT / "packaging" / "requirements-vc-runtime.txt"

# DeepFilterNet 3 command-line tool, model built in. MIT / Apache-2.0 (code and weights).
DEEP_FILTER = (
    "https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/deep-filter-0.5.6-x86_64-pc-windows-msvc.exe",
    "75e11fa16445f560cb6b021521ddb89e89270d13b83089705d98776f58fd7915",
)
DEEP_FILTER_LICENSES = [
    "https://raw.githubusercontent.com/Rikorose/DeepFilterNet/v0.5.6/LICENSE-MIT",
    "https://raw.githubusercontent.com/Rikorose/DeepFilterNet/v0.5.6/LICENSE-APACHE",
]

# ffmpeg 8.1.3, LGPL build with shared DLLs (ffmpeg.exe and ffprobe.exe share them: half the size).
# A month-end "autobuild" release: those are kept long-term. If it ever disappears, the build
# fails here (404 or checksum); pick a newer month-end lgpl-shared build and update both values
# and FFMPEG_SOURCE.
FFMPEG = (
    "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-10-31-12-59/"
    "ffmpeg-n8.1.3-27-g8dca1586f4-win64-lgpl-shared-8.1.zip",
    "5cef7bc48e513f3cee7c881e8b2999d835541edb1846c3e89443a67f8f8556ab",
)
FFMPEG_SOURCE = """ffmpeg bundled with AudioClean
version: n8.1.3-27-g8dca1586f4 (LGPL v2.1 or later build, shared libraries)
source code of this exact version: https://github.com/FFmpeg/FFmpeg/tree/8dca1586f4
build scripts used: https://github.com/FFmpeg-Builds/FFmpeg-Builds/tree/autobuild-2026-10-31-12-59
binaries: {url}
The DLLs in tools/ can be replaced with your own build of the same version.
"""

# Parts of the standard library the app never uses (keeps the download smaller).
STDLIB_TRIM = ["test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data"]

RUN_PY = '''"""Entry point of the portable package: pythonw.exe app\\\\run.py [args]."""
import sys
from pathlib import Path

from audioclean import paths

paths.PORTABLE_SCRIPT = Path(__file__).resolve()

from audioclean.cli import main  # noqa: E402

sys.exit(main())
'''

# Double-click: install, in a visible window. Drop files on it: clean them at the default level.
# `start ""` returns at once so no console window stays open. The first check catches running it
# from inside the zip (Windows shows zip contents without extracting the other files).
LAUNCHER_CMD = (
    "@echo off\r\n"
    'if not exist "%~dp0python\\pythonw.exe" (\r\n'
    "  echo Please extract the zip first, then double-click AudioClean.cmd in the extracted folder.\r\n"
    "  pause\r\n"
    "  exit /b 1\r\n"
    ")\r\n"
    'if "%~1"=="" (\r\n'
    "  title AudioClean setup\r\n"
    '  "%~dp0python\\python.exe" "%~dp0app\\run.py" --setup\r\n'
    "  if not defined AUDIOCLEAN_NO_PAUSE pause\r\n"
    "  exit /b\r\n"
    ")\r\n"
    'start "" "%~dp0python\\pythonw.exe" "%~dp0app\\run.py" %*\r\n'
)

# A ._pth file next to python311.dll makes this Python ignore PYTHONHOME/PYTHONPATH and the
# registry (another Python installed on the PC can't break it) and sets sys.path explicitly.
PTH_FILE = "python311.zip\r\n.\r\nLib\r\nDLLs\r\n..\\app\r\n"  # no "import site": user site-packages stay out

# The Visual C++ runtime DLLs some binaries import. Python only ships vcruntime140*.dll.
VC_RUNTIME = ["msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "concrt140.dll"]


def _download(url: str, dest: Path) -> None:
    print(f"downloading {url.rsplit('/', 1)[-1]} ...", flush=True)
    with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_pinned(url: str, sha256: str, cache: Path) -> Path:
    """Download url into cache once; refuse it unless its SHA-256 matches."""
    dest = cache / url.rsplit("/", 1)[-1]
    if not dest.exists():
        part = dest.with_name(dest.name + ".part")
        _download(url, part)
        part.replace(dest)
    if _sha256(dest) != sha256:
        dest.unlink()
        raise SystemExit(f"checksum mismatch for {dest.name}: refusing to bundle it")
    return dest


def extract_ffmpeg(zip_path: Path, tools: Path, licenses: Path) -> None:
    """ffmpeg.exe, ffprobe.exe and their DLLs into tools/ (not ffplay, docs, presets)."""
    tools.mkdir(parents=True, exist_ok=True)
    licenses.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            parts = Path(info.filename).parts
            if len(parts) == 3 and parts[1] == "bin":
                name = parts[2].lower()
                if name in ("ffmpeg.exe", "ffprobe.exe") or name.endswith(".dll"):
                    with z.open(info) as src, open(tools / parts[2], "wb") as dst:
                        shutil.copyfileobj(src, dst)
            elif len(parts) == 2 and parts[1] == "LICENSE.txt":
                with z.open(info) as src, open(licenses / "ffmpeg-LICENSE.txt", "wb") as dst:
                    shutil.copyfileobj(src, dst)
    (licenses / "ffmpeg-source.txt").write_text(FFMPEG_SOURCE.format(url=FFMPEG[0]), encoding="utf-8")


def fetch_python(dest: Path, cache: Path) -> None:
    pkg = fetch_pinned(NUGET_URL, PYTHON_SHA256, cache)
    with zipfile.ZipFile(pkg) as z:
        for info in z.infolist():
            if info.filename.startswith("tools/") and not info.is_dir():
                rel = Path(info.filename).relative_to("tools")
                if rel.parts[0] == "Lib" and len(rel.parts) > 1 and rel.parts[1] in STDLIB_TRIM:
                    continue
                if rel.name == "LICENSE.txt" and len(rel.parts) == 1:
                    continue  # goes to licenses/ instead
                out = dest / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        with z.open("tools/LICENSE.txt") as src:
            (dest.parent / "licenses").mkdir(exist_ok=True)
            (dest.parent / "licenses" / "python-LICENSE.txt").write_bytes(src.read())


def add_vc_runtime(python_dir: Path, cache: Path) -> None:
    wheels = cache / "msvc-runtime"
    if not list(wheels.glob("*.whl")):
        subprocess.run(
            [sys.executable, "-m", "pip", "download", "--quiet", "--disable-pip-version-check", "--no-deps",
             "--require-hashes", "--platform", "win_amd64", "--python-version", "3.11", "--only-binary=:all:",
             "-d", str(wheels), "-r", str(VC_RUNTIME_REQUIREMENT)],
            check=True,
        )
    with zipfile.ZipFile(next(wheels.glob("*.whl"))) as z:
        for info in z.infolist():
            parts = Path(info.filename).parts
            # take the copies from <name>.data/data/ (not the duplicates under Scripts/)
            if len(parts) == 3 and parts[1] == "data" and parts[2].lower() in VC_RUNTIME:
                with z.open(info) as src, open(python_dir / parts[2].lower(), "wb") as dst:
                    shutil.copyfileobj(src, dst)


def install_app(app: Path) -> None:
    print("downloading Windows wheels ...", flush=True)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--target", str(app),
         "--platform", "win_amd64", "--python-version", "3.11", "--implementation", "cp", "--only-binary=:all:",
         "--no-deps", "--require-hashes", "-r", str(WINDOWS_REQUIREMENTS)],
        check=True,
    )
    shutil.copytree(ROOT / "src" / "audioclean", app / "audioclean", ignore=shutil.ignore_patterns("__pycache__"))
    (app / "run.py").write_text(RUN_PY, encoding="utf-8")


def add_tools(pkg: Path, cache: Path) -> None:
    tools, licenses = pkg / "tools", pkg / "licenses"
    extract_ffmpeg(fetch_pinned(*FFMPEG, cache), tools, licenses)
    shutil.copy2(fetch_pinned(*DEEP_FILTER, cache), tools / "deep-filter.exe")
    for url in DEEP_FILTER_LICENSES:
        name = url.rsplit("/", 1)[-1]
        target = cache / f"DeepFilterNet-{name}.txt"
        if not target.exists():
            _download(url, target)
        shutil.copy2(target, licenses / target.name)


def check_dlls(pkg: Path) -> None:
    from check_dlls import missing_imports

    missing = missing_imports(pkg)
    if missing:
        raise SystemExit(f"DLLs missing from the package (would fail on a clean PC): {sorted(missing)}")


def build(out: Path) -> Path:
    cache = out / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    pkg = out / "AudioClean"
    if pkg.exists():
        shutil.rmtree(pkg)
    pkg.mkdir(parents=True)
    fetch_python(pkg / "python", cache)
    add_vc_runtime(pkg / "python", cache)
    install_app(pkg / "app")
    add_tools(pkg, cache)
    (pkg / "AudioClean.cmd").write_bytes(LAUNCHER_CMD.encode("ascii"))
    (pkg / "python" / "python311._pth").write_bytes(PTH_FILE.encode("ascii"))
    shutil.copy2(ROOT / "packaging" / "README-ar.txt", pkg / "README-ar.txt")
    shutil.copy2(ROOT / "LICENSE", pkg / "LICENSE.txt")
    check_dlls(pkg)
    return pkg


def make_zip(pkg: Path, zip_path: Path) -> None:
    print(f"zipping {zip_path.name} ...", flush=True)
    part = zip_path.with_suffix(".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(pkg.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(pkg))
    part.replace(zip_path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--no-zip", action="store_true")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    pkg = build(args.out)
    if not args.no_zip:
        make_zip(pkg, args.out / "AudioClean-portable.zip")
    print(f"built {pkg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
