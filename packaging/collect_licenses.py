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
    shutil.copy(base / "LICENSE.txt", lic / "python" / "LICENSE.txt")
    rows.append(("Python", "PSF-2.0", "interpreter and standard library; its LICENSE.txt also covers the "
                 "bundled bzip2, libffi, OpenSSL (Apache-2.0), Tcl/Tk and the Microsoft Visual C++ runtime "
                 "(redistributable code)"))
    tcl = next(base.glob("tcl/*/license.terms"), None)
    if tcl:
        (lic / "tcl-tk").mkdir()
        shutil.copy(tcl, lic / "tcl-tk" / "license.terms")
        rows.append(("Tcl/Tk", "TCL (BSD-style)", "GUI toolkit used by tkinter"))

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
