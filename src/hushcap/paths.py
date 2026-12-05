"""Portable mode: the Windows app keeps its data in its own folder.

When hushcap runs as the Windows app (`hushcap.exe` from the zip) and its folder is writable, it
keeps everything next to the executable, so the folder can be moved, copied to a USB stick or
deleted as a whole:

    hushcap\\hushcap.exe
    hushcap\\settings.json
    hushcap\\models\\
    hushcap\\transcripts\\      (default; any other folder can be chosen in the settings)

Elsewhere (pip/pipx installs, the Linux .deb in read-only /opt, a zip extracted into a read-only
folder such as Program Files) the per-user directories are used instead. $HUSHCAP_CONFIG,
$HUSHCAP_MODELS and --models-dir override both.
"""

from __future__ import annotations

import functools
import os
import sys
import tempfile
from pathlib import Path


def app_dir() -> Path | None:
    """The folder of the frozen executable, or None when running from a Python installation."""
    if not getattr(sys, "frozen", False):
        return None
    return Path(sys.executable).resolve().parent


@functools.cache
def portable_dir() -> Path | None:
    """The app folder when portable mode applies (Windows app, writable folder), else None."""
    folder = app_dir()
    if folder is None or sys.platform != "win32":
        return None
    return folder if _writable(folder) else None


def _writable(folder: Path) -> bool:
    # os.access() ignores Windows ACLs (e.g. Program Files), so actually try to create a file
    try:
        fd, name = tempfile.mkstemp(prefix=".hushcap-write-test-", dir=folder)
    except OSError:
        return False
    os.close(fd)
    os.unlink(name)
    return True
