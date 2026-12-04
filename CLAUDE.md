# hushcap — notes for Claude Code

Private, offline live captions for desktop audio (system audio or microphone), Linux + Windows.
Python package in `src/hushcap`, CLI entry `hushcap`. Read this file first; project skills live in
`.claude/skills/`.

## Commands

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"   # Windows: .venv\Scripts\pip
ruff check . && pytest                                       # must stay green (no models needed)
hushcap download && hushcap                                  # real run (models: ~110 MB, per-user data dir)
hushcap run --file x.wav --console --save out.txt --debug    # replay a WAV in real time, print stats
python tools/eval_wer.py                                     # accuracy benchmark (see skill eval-accuracy)
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 -Python <python.org python.exe>
```

## Layout

| Path | What |
|---|---|
| `src/hushcap/engine.py` | `CaptionEngine`: phrase buffer, background re-transcription, settled vs tentative text, split/finalize |
| `src/hushcap/models.py` | model registry (`MODELS`, `REQUIRED`), pinned SHA-256, atomic verified download, loaders |
| `src/hushcap/audio.py` | sources: WASAPI loopback / PulseAudio monitor (`soundcard`), mic, WAV replay (stdlib `wave`) |
| `src/hushcap/text.py` | token→word grouping, casing fixes, repeated-word removal at splits |
| `src/hushcap/app.py` | `CaptureSession` thread: owns source + engine + transcript writer; UI talks to it via messages/commands (protocol in the module docstring) |
| `src/hushcap/settings.py` | `Settings` dataclass in `settings.json` (config dir, `$HUSHCAP_CONFIG`), validated, atomic save, BOM-tolerant |
| `src/hushcap/transcript.py` | `Segment`, `TranscriptWriter` (.txt with wall-clock times, optional .srt), `write_segments` |
| `src/hushcap/ui.py` | `CaptionWindow` (Tk: right-click menu, `SettingsDialog`, status line, scrollback, shortcuts, first-run consent prompt) and `run_console` |
| `src/hushcap/cli.py` | argparse CLI: `run` (default), `download`, `models`, `devices`; CLI options override settings for one run |
| `packaging/` | PyInstaller entry, icon generator, license collector; `windows/` build script + spec |
| `tests/` | unit tests; engine tests use synthetic audio + fake recognizer |
| `tools/eval_wer.py` | EDACC Indian-English WER benchmark (downloads data at run time) |

## How the engine works (and why)

- One recognizer: NVIDIA **Parakeet-TDT 110M int8** via sherpa-onnx `OfflineRecognizer`, plus **Silero VAD**.
- The *open phrase* is re-transcribed on a background thread every `step`=0.25 s. Words older than
  `edge`=0.5 s are settled (white), newer ones tentative (gray). Pause ≥ `silence`=0.6 s → one final
  pass. Phrases > `max_phrase`=6 s are split at a word boundary keeping `context`=1.5 s left context.
- Re-transcribing whole phrases (not short chunks + local agreement) is what keeps accuracy near
  offline quality. Chunked re-decoding was tried and was clearly worse (≈18.6% vs ≈11% WER).
- Baseline to protect (EDACC Indian English, 569 words, real-time replay, i7-10750H):
  **WER ≈ 11.2%, RAM ≈ 340 MB avg / 357 MB max, settle lag ≈ 0.96 s, ~2.7 display updates/s.**
  Goal set by the maintainer: use less RAM than Windows Live Captions (~380 MB) with equal or better
  quality. Re-run the benchmark after any engine or model change.

## Rules

- **Licensing (strict, maintainer requirement):** only components with well-known open licenses.
  Before adding a model or dependency, follow `.claude/skills/license-check`. Verify the license of
  the *original upstream checkpoint*, not only the converted copy. Rejected so far: Kroko ASR
  (license unclear), NeMo streaming FastConformer models (NGC Terms of Use, not open), `soundfile`
  in builds (bundles LGPL libsndfile). Models are never committed or bundled; they are downloaded.
- Do not publish benchmark comparisons against commercial products (e.g. Windows Live Captions).
- **Privacy:** no telemetry, no network access except model download, and in the window the user
  must consent first (`--download` is the explicit opt-in for scripts).
- Keep Python 3.9 compatible (`from __future__ import annotations`), ruff clean, tests green.
- Never send keystrokes/mouse input to the user's desktop to test the GUI; use `--download`,
  `--file`, a small harness that builds `CaptionWindow` with a fake session (and calls
  `open_settings()` / `menu.post()`), and screenshots of the hushcap window only. Point
  `HUSHCAP_CONFIG` at a temp dir so the user's real settings are untouched.
- Transcripts are opt-in (off by default), contain finalized text only (never audio) and the UI
  shows ● REC while writing.
- Git: the maintainer reviews first — **do not commit or push unless explicitly asked.**
  Default branch `main`. There is no CI (removed on purpose).

## Status

- v0.1.0 is complete on `main`: engine, CLI, Tk window (right-click menu, settings dialog +
  settings.json, pause/resume, source/device switching, opt-in transcripts .txt/.srt, status line,
  scrollback, shortcuts, remembered geometry, light theme, DPI awareness), verified downloads,
  tests, eval tool.
- Windows app build works (`packaging/windows/`): `hushcap.exe` + `hushcap-cli.exe`, ~38 MB zip,
  third-party notices included. Unsigned (SmartScreen warning). The GitHub release v0.1.0 is
  published manually by the maintainer with the zip + `.sha256` (check the Releases page).
- Known/unresolved: once, unpacking during first-run download stalled in `hushcap.exe` and could not
  be reproduced afterwards; installs are now atomic so a stall cannot leave a broken model.

## Next: Ubuntu

- Develop and test in **WSL2 Ubuntu** (WSLg provides X11/Wayland and a PulseAudio server), then do a
  final check on a real Ubuntu desktop (VM or hardware) for GNOME Wayland behaviour.
- To verify: `soundcard` loopback via the default sink's monitor source (PulseAudio/PipeWire),
  Tk always-on-top under Wayland (GNOME ignores it; README documents the workaround), fonts.
- Packaging candidates: PyInstaller onedir tarball and/or AppImage built on the oldest supported
  Ubuntu LTS (glibc compatibility); a `.desktop` entry + icon (`src/hushcap/assets/hushcap.png`).
  Re-run the license collection for the Linux bundle (system libs differ from Windows).
