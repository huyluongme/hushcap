"""User settings, stored as JSON in the per-user config directory (or next to hushcap.exe for the
portable Windows app, see `hushcap.paths`).

Unknown keys are ignored and invalid values fall back to defaults, so a hand-edited or older
settings file can never stop the app from starting.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

from hushcap.paths import portable_dir

CHOICES = {
    "source": ("system", "microphone"),
    "position": ("top", "bottom"),
    "theme": ("dark", "light"),
}
RANGES = {
    "font_size": (8, 72),
    "lines": (1, 12),
    "opacity": (0.3, 1.0),
    "threads": (1, 16),
}


@dataclass
class Settings:
    source: str = "system"  # "system" (what the computer plays) or "microphone"
    device: str = ""  # device name; "" = the system default device
    font_size: int = 18
    lines: int = 3  # visible caption lines (sets the window height)
    opacity: float = 0.9
    position: str = "top"  # where a new window opens: "top" or "bottom" of the screen
    theme: str = "dark"
    show_tentative: bool = True  # show the newest, still-changing words in gray
    always_on_top: bool = True
    threads: int = 2  # CPU threads for speech recognition
    save_transcripts: bool = False  # write finalized captions to a file (off by default: privacy)
    transcript_dir: str = ""  # "" = default_transcript_dir()
    write_srt: bool = False  # also write a .srt subtitle file next to the .txt
    geometry: str = ""  # last window geometry "WxH+X+Y" ("" = place by `position`)

    def validated(self) -> Settings:
        s = replace(self)
        defaults = Settings()
        for name, allowed in CHOICES.items():
            if getattr(s, name) not in allowed:
                setattr(s, name, getattr(defaults, name))
        for name, (lo, hi) in RANGES.items():
            setattr(s, name, type(getattr(defaults, name))(min(max(getattr(s, name), lo), hi)))
        return s

    def transcript_path(self) -> Path:
        """The transcript folder. A relative `transcript_dir` is relative to the folder of the
        settings file (the app folder in portable mode), so a moved app folder keeps working."""
        if not self.transcript_dir:
            return default_transcript_dir()
        path = Path(self.transcript_dir).expanduser()
        return path if path.is_absolute() else config_dir() / path


def transcript_dir_setting(folder: str) -> str:
    """What to store for a folder chosen by the user: "" for the default folder, a path relative to
    the settings folder when it lies inside it (portable app folder), else the path as given."""
    folder = folder.strip()
    if not folder:
        return ""
    path = Path(folder).expanduser()
    if not path.is_absolute():
        return folder
    if _same_path(path, default_transcript_dir()):
        return ""
    base = config_dir()
    if portable_dir() is not None:
        try:
            return str(path.resolve().relative_to(base.resolve()))
        except ValueError:
            pass
    return folder


def _same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def config_dir() -> Path:
    """$HUSHCAP_CONFIG, else the app folder (portable Windows app), else the platform's per-user
    config directory."""
    env = os.environ.get("HUSHCAP_CONFIG")
    if env:
        return Path(env).expanduser()
    portable = portable_dir()
    if portable:
        return portable
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "hushcap"


def settings_path() -> Path:
    return config_dir() / "settings.json"


def default_transcript_dir() -> Path:
    portable = portable_dir()
    if portable:
        return portable / "transcripts"
    docs = documents_dir()
    return (docs if docs and docs.is_dir() else Path.home()) / "hushcap"


def documents_dir() -> Path | None:
    """The user's Documents folder: the Windows shell folder (may be redirected, e.g. to OneDrive),
    the XDG documents dir on Linux (may be localized, e.g. "Tài liệu"), else ~/Documents."""
    if sys.platform == "win32":
        try:
            import ctypes

            buf = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:  # CSIDL_PERSONAL
                return Path(buf.value)
        except (AttributeError, OSError):
            pass
    elif sys.platform != "darwin":
        found = _xdg_user_dir("DOCUMENTS")
        if found:
            return found
    return Path.home() / "Documents"


def _xdg_user_dir(name: str) -> Path | None:
    """Read XDG_<name>_DIR from user-dirs.dirs (format: XDG_DOCUMENTS_DIR="$HOME/Documents")."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
    try:
        lines = config.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    for line in lines:
        key, sep, value = line.strip().partition("=")
        if sep and key == f"XDG_{name}_DIR":
            value = value.strip().strip('"').replace("$HOME", str(Path.home()))
            path = Path(value)
            return path if path.is_absolute() and path != Path.home() else None  # $HOME means "disabled"
    return None


def _valid_type(value, default) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, str)


def load(path: Path | None = None) -> Settings:
    path = path or settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))  # tolerate a BOM (e.g. Notepad)
    except (OSError, ValueError):
        return Settings()
    settings = Settings()
    if isinstance(data, dict):
        for f in fields(Settings):
            value = data.get(f.name)
            if value is not None and _valid_type(value, getattr(settings, f.name)):
                default = getattr(settings, f.name)
                setattr(settings, f.name, float(value) if isinstance(default, float) else value)
    return settings.validated()


def save(settings: Settings, path: Path | None = None) -> Path:
    """Write atomically (temp file + rename), so a crash never leaves a truncated file."""
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".settings-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(settings.validated()), f, indent=2)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return path


def update(path: Path | None = None, **changes) -> Settings:
    """Re-read the file, apply `changes`, save. Used for small updates such as the window geometry."""
    settings = replace(load(path), **changes)
    save(settings, path)
    return settings
