"""Copy the license texts of everything bundled in a frozen build, and write THIRD_PARTY_NOTICES.txt.

    python packaging/collect_licenses.py dist/hushcap

Run it with the same Python environment that produced the build.
"""

from __future__ import annotations

import shutil
import sys
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Python distributions that end up in the bundle: (name, license, note)
PACKAGES = [
    ("sherpa-onnx", "Apache-2.0", "speech recognition runtime (k2-fsa)"),
    ("numpy", "BSD-3-Clause", "includes notices for bundled components (e.g. OpenBLAS) in its license file"),
    ("soundcard", "BSD-3-Clause", "audio capture"),
    ("cffi", "MIT-0", "used by soundcard"),
    ("pycparser", "BSD-3-Clause", "used by cffi"),
    ("pyinstaller", "GPL-2.0 with bootloader exception",
     "only the bootloader is bundled; the exception allows distributing it with any program"),
]

ONNXRUNTIME_MIT = """MIT License

Copyright (c) Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def license_files(name: str) -> list[Path]:
    dist = distribution(name)
    keys = ("LICEN", "COPYING", "NOTICE")
    return [Path(dist.locate_file(f)) for f in dist.files or [] if any(k in f.name.upper() for k in keys)]


# Distribution libraries PyInstaller copies on some Linux builds (Ubuntu 22.04's Python links them):
# (bundled file glob, Debian package doc dir glob, name, license, note)
LINUX_SYSTEM_LIBS = [
    ("libBLT*", "tk8.6-blt2.5", "BLT", "MIT-style and TCL", "Tk extension linked by the distribution's tkinter"),
    ("libmpdec*", "libmpdec*", "mpdecimal", "BSD-2-Clause", "decimal arithmetic for Python's decimal module"),
]


def _linux_system_libraries(out: Path, lic: Path) -> list[tuple[str, str, str]]:
    rows = []
    for lib_glob, doc_glob, name, spdx, note in LINUX_SYSTEM_LIBS:
        if not any(out.rglob(lib_glob)):
            continue
        doc = sorted(Path("/usr/share/doc").glob(f"{doc_glob}/copyright"))
        if not doc:
            sys.exit(f"{lib_glob} is bundled but no license file was found for it under /usr/share/doc")
        (lic / name).mkdir()
        shutil.copy(doc[-1], lic / name / "copyright")
        rows.append((name, spdx, note))
    return rows


def main(out_dir: str) -> int:
    out = Path(out_dir)
    if not out.is_dir():
        sys.exit(f"{out} is not a build directory")
    lic = out / "licenses"
    if lic.exists():
        shutil.rmtree(lic)
    lic.mkdir()
    rows = [("hushcap", "MIT", "this application")]

    shutil.copy(ROOT / "LICENSE", out / "LICENSE.txt")
    for name, spdx, note in PACKAGES:
        try:
            files = license_files(name)
        except PackageNotFoundError:
            sys.exit(f"{name} is not installed in this environment; build and collect with the same venv")
        if not files:
            sys.exit(f"no license file found for {name}")
        for i, f in enumerate(files):
            target = lic / name / (f.name if i == 0 else f"{i}-{f.name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, target)
        rows.append((name, spdx, note))

    (lic / "onnxruntime").mkdir()
    (lic / "onnxruntime" / "LICENSE").write_text(ONNXRUNTIME_MIT, encoding="utf-8")
    rows.append(("ONNX Runtime", "MIT", "inference engine shipped inside sherpa-onnx"))

    base = Path(sys.base_prefix)
    (lic / "python").mkdir()
    if sys.platform == "win32":  # python.org build: one LICENSE.txt covers what its installer bundles
        shutil.copy(base / "LICENSE.txt", lic / "python" / "LICENSE.txt")
        rows.append(("Python", "PSF-2.0", "interpreter and standard library; its LICENSE.txt also covers the "
                     "bundled bzip2, libffi, OpenSSL (Apache-2.0), Tcl/Tk and the Microsoft Visual C++ runtime "
                     "(redistributable code)"))
        tcl = next(base.glob("tcl/*/license.terms"), None)
        tcl_files = [("license.terms", tcl)] if tcl else []
    else:  # distribution Python (Debian/Ubuntu): license texts are the packages' copyright files
        ver = f"{sys.version_info.major}.{sys.version_info.minor}"
        doc = Path("/usr/share/doc")
        py = next((p for p in (doc / f"libpython{ver}-minimal/copyright", doc / f"python{ver}/copyright")
                   if p.is_file()), None)
        if not py:
            sys.exit(f"no license file found for Python {ver} under {doc}")
        shutil.copy(py, lic / "python" / "copyright")
        rows.append(("Python", "PSF-2.0", "interpreter and standard library (libssl, libffi, zlib, bz2 and "
                     "lzma come from the system, not the bundle)"))
        tcl_files = [(f"{name}-copyright", p) for name in ("tcl", "tk")
                     for p in sorted(doc.glob(f"lib{name}8.*/copyright"))[-1:]]
        if len(tcl_files) != 2:
            sys.exit(f"no Tcl/Tk copyright files found under {doc} (install python3-tk)")
    if tcl_files:
        (lic / "tcl-tk").mkdir()
        for name, f in tcl_files:
            shutil.copy(f, lic / "tcl-tk" / name)
        rows.append(("Tcl/Tk", "TCL (BSD-style)", "GUI toolkit used by tkinter"))
    if sys.platform != "win32":
        rows += _linux_system_libraries(out, lic)

    width = max(len(r[0]) for r in rows)
    lines = [
        "hushcap - third-party notices",
        "=" * 30,
        "",
        "This build bundles the components below. Their full license texts are in the",
        "'licenses' folder next to this file.",
        "",
        *[f"  {n.ljust(width)}  {spdx:36s} {note}" for n, spdx, note in rows],
        "",
        "Speech models are NOT bundled. On first run hushcap downloads, with your permission:",
        "  - Parakeet-TDT 110M by NVIDIA, CC-BY-4.0 (https://huggingface.co/nvidia/parakeet-tdt_ctc-110m),",
        "    ONNX conversion by the sherpa-onnx project",
        "  - Silero VAD, MIT (https://github.com/snakers4/silero-vad)",
        "",
    ]
    (out / "THIRD_PARTY_NOTICES.txt").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {out / 'THIRD_PARTY_NOTICES.txt'} and {sum(1 for _ in lic.rglob('*') if _.is_file())} license files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "dist/hushcap"))
