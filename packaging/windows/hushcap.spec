# PyInstaller spec for the Windows release. Build with packaging/windows/build.ps1.
#
# Produces dist/hushcap/ with two executables sharing one runtime:
#   hushcap.exe      windowed app (double-click: captions for system audio)
#   hushcap-cli.exe  console app (hushcap-cli download / models / --console / --mic ...)
# Models are not bundled; the app downloads them on first run after asking the user.

import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

ROOT = Path(SPECPATH).resolve().parents[1]  # noqa: F821 (SPECPATH is defined by PyInstaller)
PKG = ROOT / "src" / "hushcap"
VERSION = re.search(r'__version__ = "([^"]+)"', (PKG / "__init__.py").read_text()).group(1)
ICON = str(PKG / "assets" / "hushcap.ico")


def version_info(exe_name: str) -> VSVersionInfo:
    nums = tuple(int(x) for x in re.findall(r"\d+", VERSION)[:3]) + (0,)
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[
            StringFileInfo([StringTable("040904B0", [
                StringStruct("ProductName", "hushcap"),
                StringStruct("FileDescription", "hushcap - private, offline live captions"),
                StringStruct("FileVersion", VERSION),
                StringStruct("ProductVersion", VERSION),
                StringStruct("OriginalFilename", exe_name),
                StringStruct("LegalCopyright", "Copyright (c) 2026 Huy Luong Duc. MIT License."),
            ])]),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ],
    )


a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=collect_dynamic_libs("sherpa_onnx"),
    datas=[(str(PKG / "assets"), "hushcap/assets")],
    hiddenimports=[],
    excludes=[
        "soundfile",  # not used (WAV is read with the stdlib); keeps LGPL libsndfile out of the bundle
        "psutil",  # optional --debug statistics only
        "PIL", "pytest", "ruff", "setuptools", "pip",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

common = dict(debug=False, bootloader_ignore_signals=False, strip=False, upx=False, icon=ICON,
              exclude_binaries=True)
gui = EXE(pyz, a.scripts, [], name="hushcap", console=False,  # noqa: F821
          version=version_info("hushcap.exe"), **common)
cli = EXE(pyz, a.scripts, [], name="hushcap-cli", console=True,  # noqa: F821
          version=version_info("hushcap-cli.exe"), **common)

COLLECT(gui, cli, a.binaries, a.datas, strip=False, upx=False, name="hushcap")  # noqa: F821
