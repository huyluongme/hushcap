---
name: build-windows
description: Build and verify the Windows release of hushcap (hushcap.exe + hushcap-cli.exe zip). Use when asked to build, package or release for Windows.
---

# Windows build and verification

## Build

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 -Python <python.org python.exe>
```

- Use a python.org CPython 3.9+ 64-bit. Pythons bundled with other tools (e.g. ESP-IDF) may be
  first on PATH; pass `-Python` explicitly. `py -0p` lists installed interpreters.
- Output: `dist\hushcap\` and `dist\hushcap-<version>-windows-x64.zip` + `.sha256`.
- The script reuses `.venv-build`; delete it (and `build\`, `dist\`) for a fully clean build.

## Verify before handing it over

1. `dist\hushcap\hushcap-cli.exe --version` and `models --models-dir <dir>`.
2. Missing models in console mode → exit code 2 with "run: hushcap download".
3. Transcribe a known WAV: `hushcap-cli.exe run --file sample.wav --console --models-dir <dir> --save out.txt`
   (sample: `https://huggingface.co/csukuangfj/sherpa-onnx-nemo-ctc-en-conformer-small/resolve/main/test_wavs/0.wav`,
   expected "After early nightfall the yellow lamps would light up here and there the squalid quarter of the brothels").
4. GUI first run without touching the user's keyboard: `hushcap.exe --models-dir <empty dir> --file sample.wav --download`,
   watch the models dir (no `.part`/`.unpack-*` left, model installed) and take a screenshot of the
   `TkTopLevel` window titled "hushcap". Never use SendKeys/mouse automation on the user's desktop.
5. System audio: `hushcap-cli.exe --console` for a few seconds → stderr shows "listening to system audio (...)".
6. Bundle hygiene: no `sndfile`/`soundfile`/`psutil` files in `_internal`; `THIRD_PARTY_NOTICES.txt`
   and `licenses\` present (see skill license-check).

## Release (manual, maintainer)

GitHub → Releases → new release, tag `v<version>`, notes from `CHANGELOG.md`, attach the zip and
`.sha256`. Bump `__version__` in `src/hushcap/__init__.py` and add a CHANGELOG entry first.
