"""Entry point: run.py [--level normal|light|strong] [--install|--uninstall|--setup] PATH..."""

import argparse
import logging
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from audioclean import notify, paths, pipeline, shellmenu
from audioclean.formats import SUPPORTED_EXTS
from audioclean.jobqueue import STALE_REASON, Job, WorkerReport, enqueue, run_worker
from audioclean.levels import COMPARE_VARIANTS, Level
from audioclean.paths import app_home, install_dir, log_path, package_root
from audioclean.tools import find_tools

log = logging.getLogger("audioclean")

PROGRESS_TAG = "progress"  # progress toasts share this tag, so each one replaces the last


def _setup_logging() -> None:
    path = str(log_path())
    root = logging.getLogger()
    for h in list(root.handlers):
        if getattr(h, "_audioclean", False):
            if h.baseFilename == path:
                return
            root.removeHandler(h)
            h.close()
    handler = logging.FileHandler(path, encoding="utf-8")
    handler._audioclean = True
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.INFO)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def _parse(argv):
    p = _Parser(prog="AudioClean", add_help=False)
    p.add_argument("--level", default=Level.NORMAL.value, choices=[level.value for level in Level])
    g = p.add_mutually_exclusive_group()
    g.add_argument("--install", action="store_true")
    g.add_argument("--uninstall", action="store_true")
    g.add_argument("--setup", action="store_true")  # AudioClean.cmd double-click: install with a window
    p.add_argument("paths", nargs="*")
    return p.parse_args(argv)


# --- install / update -------------------------------------------------------------------------

RENAME_RETRY_DELAY = 0.5  # seconds between tries while the closed old version releases its files


def _rename(a: Path, b: Path) -> None:
    a.rename(b)


def _process_query(folder: Path) -> str:
    """PowerShell that prints the PIDs of processes whose program file is inside folder."""
    quoted = str(folder).replace("'", "''")  # PowerShell escapes ' by doubling it
    return (
        "Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith("
        f"'{quoted}\\', [StringComparison]::OrdinalIgnoreCase) }} | ForEach-Object {{ $_.Id }}"
    )


def _processes_running_from(folder: Path) -> list[int]:
    """PIDs of programs started from inside folder (an older AudioClean, ffmpeg or deep-filter)."""
    if sys.platform != "win32":
        return []
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _process_query(folder)],
        capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return [int(x) for x in result.stdout.split() if x.isdigit() and int(x) != os.getpid()]


def _stop_processes_in(folder: Path) -> int:
    pids = _processes_running_from(folder)
    for pid in pids:
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    return len(pids)


def _close_running(folder: Path, say) -> None:
    """Close an older copy still running from folder (Windows lets the folder be renamed
    while it runs, so it would keep running from the old files)."""
    if not folder.exists():
        return
    closed = _stop_processes_in(folder)
    if closed:
        say(f"\nClosed {closed} running older AudioClean process(es).", end=" ", flush=True)
        log.info("closed %d running old process(es) in %s", closed, folder)


def _move_aside(target: Path, old: Path) -> None:
    """Rename the old install out of the way, retrying while closed processes release files."""
    for attempt in range(10):
        try:
            _rename(target, old)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(RENAME_RETRY_DELAY)


def _copy_package(src: Path, target: Path, say=lambda *a, **k: None) -> None:
    """Install a fresh copy, replacing an older one automatically (closing it if it runs)."""
    staging = target.with_name(target.name + ".new")
    old = target.with_name(target.name + ".old")
    shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(src, staging)
    if target.exists():
        _close_running(old, say)  # leftovers of an earlier update
        shutil.rmtree(old, ignore_errors=True)
        _close_running(target, say)
        _move_aside(target, old)
    staging.rename(target)
    shutil.rmtree(old, ignore_errors=True)


def _english_reason(exc: BaseException) -> str:
    import errno

    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "not enough free disk space"
    if isinstance(exc, PermissionError):
        return "files are in use; wait for running jobs to finish and try again"
    return "unexpected error"


def _arabic_install_reason(exc: BaseException) -> str:
    import errno

    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "المساحة غير كافية على القرص"
    if isinstance(exc, PermissionError):
        return "الملفات مستخدمة حاليًا. انتظر انتهاء المعالجة وحاول مرة ثانية"
    return str(exc)


def _self_install(console: bool = False) -> int:
    """Double-clicked AudioClean.cmd: copy the package to the install folder and add the menu.

    console=True: every step is printed in the window (English: the console can't show Arabic).
    """
    say = print if console else (lambda *a, **k: None)
    src, target = package_root(), install_dir()
    installed = [target / p.relative_to(src) for p in paths.launcher()]
    say("AudioClean setup\n")
    try:
        if src.resolve() != target.resolve():
            notify.notify(notify.TITLE, "جارٍ التثبيت…")
            say(f"{'Updating' if target.exists() else 'Installing to'} {target} ...", end=" ", flush=True)
            _copy_package(src, target, say)
            say("done")
        say("Right-click menu ...", end=" ", flush=True)
        shellmenu.install(installed)
        say("done")
    except OSError as exc:
        log.exception("self-install failed")
        say(f"\nFAILED: {_english_reason(exc)}\n  details: {exc}")
        notify.notify(notify.TITLE, f"تعذّر التثبيت: {_arabic_install_reason(exc)}")
        return 1
    log.info("installed to %s", target)
    say("\nReady. Right-click any audio or video file and choose the cleaning menu.")
    say("You can delete the downloaded zip and folder now.")
    notify.notify(notify.TITLE, "تم التثبيت. اضغط بالزر الأيمن على أي ملف صوت أو فيديو ← تنقية الصوت")
    return 0


def _shell(install: bool) -> int:
    if paths.launcher() is None:
        log.error("--install/--uninstall only work from the packaged app")
        return 2
    try:
        if install:
            shellmenu.install(paths.launcher())
            notify.notify(notify.TITLE, "تم تثبيت قائمة تنقية الصوت")
        else:
            shellmenu.uninstall()
            notify.notify(notify.TITLE, "تمت إزالة قائمة تنقية الصوت")
    except OSError as exc:
        log.exception("shell menu change failed")
        notify.notify(notify.TITLE, f"تعذّر تعديل القائمة: {exc}")
        return 1
    return 0


# --- processing -------------------------------------------------------------------------------

def _compare(src: Path) -> Path:
    """Temporary "مقارنة": the same file cleaned 5 ways (<name>_clean_1 ... _clean_5)."""
    tools = find_tools()
    out = src
    for i, variant in enumerate(COMPARE_VARIANTS, start=1):
        notify.notify(notify.TITLE, f"مقارنة: نسخة {i} من {len(COMPARE_VARIANTS)}", tag=PROGRESS_TAG)
        out = pipeline.clean_file(src, Level.COMPARE, tools, app_home() / "tmp" / uuid.uuid4().hex, variant=variant)
    return out


def _handle(job: Job) -> Path:
    """Clean one queued file; failures are raised with a short Arabic reason for the toast."""
    t0 = time.perf_counter()

    def on_part(i: int, n: int) -> None:
        if n > 1:
            notify.notify(notify.TITLE, f"جارٍ التنظيف… (جزء {i} من {n})", tag=PROGRESS_TAG)

    try:
        if job.level == Level.COMPARE:
            out = _compare(Path(job.path))
        else:
            out = pipeline.clean_file(Path(job.path), Level(job.level), find_tools(),
                                      app_home() / "tmp" / uuid.uuid4().hex, on_part=on_part)
    except Exception as exc:
        log.exception("failed %s (level=%s)", job.path, job.level)
        raise RuntimeError(pipeline.arabic_reason(exc)) from exc
    log.info("done %s -> %s (level=%s, %.1fs)", job.path, out.name, job.level, time.perf_counter() - t0)
    return out


def _on_worker_start() -> None:
    # Only the worker holding the lock uses tmp/, so anything there was left by a killed job
    # (an update closes a running copy, logoff, power loss): up to GBs of WAV files.
    shutil.rmtree(app_home() / "tmp", ignore_errors=True)
    notify.notify(notify.TITLE, "جارٍ التنظيف…", tag=PROGRESS_TAG)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    _setup_logging()
    try:
        args = _parse(argv)
    except ValueError as exc:
        log.error("usage error: %s (argv=%r)", exc, argv)
        return 2
    if args.install or args.uninstall:
        return _shell(args.install)
    if args.setup:
        return _self_install(console=True)
    if not args.paths:
        if paths.launcher() is not None:
            return _self_install()  # the packaged app was started with no files
        log.error("usage error: no files given")
        return 2

    rejected: list[tuple[str, str]] = []
    jobs: list[Job] = []
    for raw in args.paths:
        path = Path(raw)
        if not path.is_file():
            rejected.append((raw, "الملف غير موجود"))
        elif path.suffix.lower() not in SUPPORTED_EXTS:
            rejected.append((raw, "نوع غير مدعوم"))
        else:
            jobs.append(Job(str(path.resolve()), args.level))
    for raw, reason in rejected:
        log.warning("rejected %s: %s", raw, reason)

    home = app_home()
    owned = enqueue(home, jobs) if jobs else []
    report = run_worker(
        home,
        _handle,
        on_start=_on_worker_start,
        owned=owned,
    )
    for path, reason in report.failed:
        if reason == STALE_REASON:  # a job killed mid-way: remove its half-written output
            pipeline.remove_partials(Path(path))
    if not report.ran:
        report = WorkerReport(ran=bool(rejected))
    report.failed = rejected + report.failed
    if report.ran:
        notify.notify(*notify.summary(report))
    return 1 if report.failed else 0
