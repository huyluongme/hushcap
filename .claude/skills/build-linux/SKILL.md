---
name: build-linux
description: Build and verify the Linux release of hushcap (hushcap_<version>_amd64.deb for Ubuntu 22.04+). Use when asked to build, package or release for Linux/Ubuntu.
---

# Linux .deb build and verification

## Build

```bash
packaging/linux/build-in-container.sh   # release: inside ubuntu:22.04 (podman or docker)
packaging/linux/build-deb.sh            # quick check with this machine's python3
```

- Output: `dist/hushcap/` (PyInstaller bundle) and `dist/hushcap_<version>_amd64.deb` + `.sha256`.
- A .deb only runs on the Ubuntu release it was built on and newer (glibc): release builds come
  from the 22.04 container. `Depends` starts with `libc6 (>= <build glibc>)`; a native build on a
  new Ubuntu is therefore not installable on older ones.
- Build venvs live in `build/venv-linux-<os><version>`; delete `build/` and `dist/` for a clean build.
- Do not `. /etc/os-release` in the script's own shell: it defines `VERSION`.

## How the bundle is kept clean (license-check)

- `packaging/linux/hushcap.spec` drops system libraries (`SYSTEM_LIBS` regex) from both
  `a.binaries` and the `SYMLINK` entries in `a.datas`; the `readline` module is excluded (GPL lib).
- Wheels vendor LGPL/GPL libraries under hashed names: sherpa-onnx ships ALSA
  (`libasound-<hash>.so`, LGPL); numpy for Python < 3.11 (2.2.x, what 22.04's Python 3.10 gets)
  ships `libgfortran` (GPL-3 + GCC exception) and `libquadmath` (LGPL-2.1+) as separate files.
  They are dropped and their users relinked to the system sonames with `patchelf` (build extra,
  not bundled): `libfoo-<hash>.so.N -> libfoo.so.N`; Depends gets libasound2 / libgfortran5
  (which pulls libquadmath0).
- `Depends` is computed: NEEDED entries of every bundled ELF not satisfied inside the bundle →
  `ldconfig -p` → `dpkg -S`, with the `t64` suffix stripped (those packages provide the old names),
  plus `libpulse0` (dlopened by soundcard).
- The build fails on any bundled `.so` outside the `ALLOWED` list in build-deb.sh (outside
  lib-dynload and numpy's own extensions): add a library there only after a license decision and
  after `collect_licenses.py` covers it.
- soundcard's PyInstaller hook imports soundcard, which needs a PulseAudio server (absent in the
  container): the spec collects its `*.py.h` files itself; the build checks `pulseaudio.py.h`.
- Bundled and licensed in `THIRD_PARTY_NOTICES.txt`: Python (Debian copyright file), Tcl/Tk,
  on 22.04 also BLT (`libBLT`, MIT-style/TCL, linked by Debian's _tkinter) and mpdecimal
  (`libmpdec`, BSD-2-Clause; not a dependency because 26.04 renamed it libmpdec4),
  numpy + OpenBLAS (its libgfortran is GPL-3 with the GCC Runtime Library Exception, listed in
  numpy's license file), sherpa-onnx, ONNX Runtime, soundcard, cffi, pycparser, PyInstaller
  bootloader. Anything new in `find dist/hushcap -name '*.so*'` needs a license decision first.

## Verify before handing it over

1. `dpkg-deb -I dist/hushcap_*.deb` (Depends, Installed-Size) and `dpkg-deb -c` (files 644/755,
   `/usr/bin/hushcap -> /opt/hushcap/hushcap`, desktop entry, icon, `/usr/share/doc/hushcap/copyright`).
2. Without installing: `dist/hushcap/hushcap --version`, `models`, `devices`, and
   `dist/hushcap/hushcap run --file <wav> --console --save out.txt` with real models.
3. `ldd dist/hushcap/_internal/sherpa_onnx/lib/_sherpa_onnx*.so | grep asound` → system library.
4. Window: `HUSHCAP_CONFIG=<tmp> dist/hushcap/hushcap run --file <wav>`, screenshot with
   `xwd -id <client id>` (see CLAUDE.md), WM_CLASS must be `hushcap` (dock icon matching).
5. Clean-system install test without root on the host: for 22.04, 24.04 and 26.04,
   `podman run --rm -v <dir with the .deb + a short WAV>:/pkg:ro -v ~/.local/share/hushcap/models:/models:ro
   ubuntu:<v>` → `apt-get install ./hushcap.deb`, `hushcap --version`,
   `hushcap run --file /pkg/x.wav --console --models-dir /models --save /tmp/out.txt`, `apt-get remove`.
   Running `dist/hushcap/hushcap` directly on a host fails if a Depends (e.g. libgfortran5) is not
   installed; that is expected.
6. Installing needs root, so the user runs `sudo apt install ./dist/hushcap_<version>_amd64.deb`;
   then check the menu entry starts it and `sudo apt remove hushcap` removes everything but the
   per-user models.

## Release (manual, maintainer)

Attach `hushcap_<version>_amd64.deb` and its `.sha256` to the GitHub release next to the Windows zip.
