import os
import sys
from pathlib import Path

import pytest

from audioclean import cli
from audioclean.formats import SUPPORTED_EXTS
from audioclean.levels import LABELS, MENU_ORDER, MENU_TITLE
from audioclean.shellmenu import BASE, install, menu_entries, uninstall

LAUNCHER = [Path(r"C:\P\python\pythonw.exe"), Path(r"C:\P\app\run.py")]


def _values(entries, key, name=""):
    return [e.value for e in entries if e.key == key and e.name == name]


def test_menu_command_uses_level():
    key = BASE.format(ext=".mp4") + r"\shell\3strong\command"
    assert _values(menu_entries(LAUNCHER), key) == [
        r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --level strong "%1"'
    ]


def test_submenu_items_in_order():
    base = BASE.format(ext=".mp3")
    entries = menu_entries(LAUNCHER)
    labels = [e.value for e in entries if e.key.startswith(base + "\\shell\\") and e.name == "MUIVerb"]
    assert labels == [LABELS[level] for level in MENU_ORDER]
    assert _values(entries, base, "SubCommands") == [""]
    assert _values(entries, base, "Icon") == [r"C:\P\python\pythonw.exe,0"]


def test_compare_item_is_last():
    key = BASE.format(ext=".mp3") + r"\shell\4compare\command"
    assert _values(menu_entries(LAUNCHER), key) == [
        r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --level compare "%1"'
    ]


def test_menu_covers_every_extension():
    keys = [e.key for e in menu_entries(LAUNCHER) if e.name == "MUIVerb" and e.value == MENU_TITLE]
    assert sorted(keys) == sorted(BASE.format(ext=ext) for ext in SUPPORTED_EXTS)


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_install_is_windows_only():
    with pytest.raises(OSError, match="Windows only"):
        install(LAUNCHER)


def test_cli_install_from_source_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIOCLEAN_HOME", str(tmp_path))
    monkeypatch.setattr(cli.paths, "PORTABLE_SCRIPT", None)
    assert cli.main(["--install"]) == 2


@pytest.mark.skipif(
    sys.platform != "win32" or not os.environ.get("AUDIOCLEAN_REGISTRY_TEST"),
    reason="writes HKCU; runs on Windows CI only (AUDIOCLEAN_REGISTRY_TEST=1)",
)
def test_install_uninstall_roundtrip_in_registry():
    import winreg

    install(LAUNCHER)
    key = BASE.format(ext=".wav") + r"\shell\1normal\command"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
        assert winreg.QueryValueEx(k, None)[0] == r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --level normal "%1"'
    uninstall()
    with pytest.raises(FileNotFoundError):
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE.format(ext=".wav"))
    uninstall()  # second uninstall is a no-op
