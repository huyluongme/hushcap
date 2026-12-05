# PyInstaller spec for the Linux release. Build with packaging/linux/build-deb.sh.
#
# Produces dist/hushcap/ with one executable, `hushcap` (window by default; every CLI command
# works too). Models are not bundled; the app downloads them on first run after asking the user.
#
# System libraries (X11, fonts, PulseAudio/ALSA clients, OpenSSL, compression, ...) are NOT
# bundled: the .deb depends on the distribution's packages instead. They then match the user's
# display server and audio daemon, get the distribution's security updates (OpenSSL), and no
# LGPL/GPL library (libpulse, libasound, libreadline, libquadmath, ...) ends up in the bundle. The
# libraries that wheels vendor under hashed names (ALSA in sherpa-onnx; libgfortran/libquadmath in
# numpy builds for Python < 3.11) are removed here and relinked to the system ones by build-deb.sh.

import importlib.util
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

ROOT = Path(SPECPATH).resolve().parents[1]  # noqa: F821 (SPECPATH is defined by PyInstaller)
PKG = ROOT / "src" / "hushcap"

# shared libraries taken from the system instead of the bundle (matched on the file name)
SYSTEM_LIBS = re.compile(
    r"^lib(X|x)\w*|^libxcb|^libxkb|^libfontconfig|^libfreetype|^libexpat|^libpng|^libbrotli|^libbz2"
    r"|^libz\.|^libpulse|^libsndfile|^libdbus|^libsystemd|^libuuid|^libbsd|^libmd\.|^libffi|^libtinfo"
    r"|^libgcc_s|^libstdc\+\+|^libasound|^libreadline|^libssl|^libcrypto|^liblzma|^libzstd"
    r"|^libgfortran|^libquadmath"
)

# soundcard's own hook imports soundcard, which needs a running PulseAudio server (none in a build
# container); collect its cffi headers (pulseaudio.py.h is read at run time) without importing it
SOUNDCARD = Path(importlib.util.find_spec("soundcard").submodule_search_locations[0])
SOUNDCARD_DATA = [(str(f), "soundcard") for f in SOUNDCARD.glob("*.py.h")]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=collect_dynamic_libs("sherpa_onnx"),
    datas=[(str(PKG / "assets"), "hushcap/assets"), *SOUNDCARD_DATA],
    hiddenimports=[],
    excludes=[
        "soundfile",  # not used (WAV is read with the stdlib); keeps LGPL libsndfile out of the bundle
        "psutil",  # optional --debug statistics only
        "readline",  # interactive-console module only; libreadline is GPL
        "PIL", "pytest", "ruff", "setuptools", "pip",
    ],
    noarchive=False,
)
# binaries, plus the SYMLINK entries PyInstaller keeps in datas (top-level links to moved libraries)
a.binaries = [b for b in a.binaries if not SYSTEM_LIBS.match(Path(b[0]).name)]
a.datas = [d for d in a.datas if not (d[2] == "SYMLINK" and SYSTEM_LIBS.match(Path(d[0]).name))]
pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(pyz, a.scripts, [], name="hushcap", console=True, exclude_binaries=True,  # noqa: F821
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False)

COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="hushcap")  # noqa: F821
