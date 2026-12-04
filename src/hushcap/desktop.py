"""Linux desktop integration: a launcher in the application menu (freedesktop .desktop entry + icon).

Installed per user (no root needed) under $XDG_DATA_HOME, by default ~/.local/share:
    applications/hushcap.desktop
    icons/hicolor/256x256/apps/hushcap.png
"""

from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path

ICON = Path(__file__).resolve().parent / "assets" / "hushcap.png"


def data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def entry_path() -> Path:
    return data_home() / "applications" / "hushcap.desktop"


def icon_path() -> Path:
    return data_home() / "icons" / "hicolor" / "256x256" / "apps" / "hushcap.png"


def launch_command() -> list[str]:
    """How the menu entry starts hushcap: the frozen executable, the `hushcap` script of this
    installation (pip/pipx), or `python -m hushcap` as a last resort."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    script = Path(sys.executable).with_name("hushcap")
    if script.is_file():
        return [str(script)]
    found = shutil.which("hushcap")
    return [found] if found else [sys.executable, "-m", "hushcap"]


def _exec_quote(arg: str) -> str:
    """Quote one argument for the Exec key (Desktop Entry Specification: reserved characters need
    double quotes, and inside them ", `, $ and \\ are escaped; a literal % is written as %%)."""
    arg = arg.replace("%", "%%")
    if arg and not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`'):
        return arg
    return '"' + "".join("\\" + c if c in '"`$\\' else c for c in arg) + '"'


def entry_text(command: list[str]) -> str:
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        "Name=hushcap",
        "GenericName=Live captions",
        "Comment=Private, offline live captions for your desktop audio",
        "Exec=" + " ".join(_exec_quote(a) for a in command),
        "Icon=hushcap",
        "Terminal=false",
        "Categories=Utility;Accessibility;",  # one main category, or menus list the app twice
        "Keywords=captions;subtitles;transcription;speech;accessibility;",
        "StartupWMClass=hushcap",
        "",
    ])


def install(command: list[str] | None = None) -> Path:
    command = command or launch_command()
    icon = icon_path()
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ICON, icon)
    entry = entry_path()
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(entry_text(command), encoding="utf-8")
    entry.chmod(0o755)
    return entry


def uninstall() -> list[Path]:
    removed = []
    for path in (entry_path(), icon_path()):
        if path.exists():
            path.unlink()
            removed.append(path)
    return removed


def describe(command: list[str]) -> str:
    return shlex.join(command)
