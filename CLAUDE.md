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
packaging/linux/build-in-container.sh                       # Linux .deb (Ubuntu 22.04 container; skill build-linux)
```

## Layout

| Path | What |
|---|---|
| `src/hushcap/engine.py` | `CaptionEngine`: phrase buffer, background re-transcription, settled vs tentative text, split/finalize |
| `src/hushcap/models.py` | model registry (`MODELS`, `REQUIRED`), pinned SHA-256, atomic verified download, loaders |
| `src/hushcap/audio.py` | sources: WASAPI loopback / PulseAudio monitor (`soundcard`), mic, WAV replay (stdlib `wave`) |
| `src/hushcap/text.py` | token→word grouping, casing fixes, repeated-word removal at splits |
| `src/hushcap/app.py` | `CaptureSession` thread: owns source + engine + transcript writer; UI talks to it via messages/commands (protocol in the module docstring) |
| `src/hushcap/settings.py` | `Settings` dataclass in `settings.json` (config dir, `$HUSHCAP_CONFIG`), validated, atomic save, BOM-tolerant; relative `transcript_dir` = relative to the settings folder |
| `src/hushcap/paths.py` | portable mode: the frozen **Windows** app keeps `settings.json`, `models\`, `transcripts\` next to `hushcap.exe` if that folder is writable (maintainer's choice, like MobaXterm); else per-user dirs. Env vars still win. Linux .deb (read-only /opt) and pip installs are not portable |
| `src/hushcap/transcript.py` | `Segment`, `TranscriptWriter` (.txt with wall-clock times, optional .srt), `write_segments` |
| `src/hushcap/ui.py` | `CaptionWindow` (Tk: right-click menu, `SettingsDialog`, status line, scrollback, shortcuts, first-run consent prompt) and `run_console` |
| `src/hushcap/desktop.py` | Linux freedesktop menu entry + icon in `$XDG_DATA_HOME` (`hushcap desktop [--remove]`) |
| `src/hushcap/cli.py` | argparse CLI: `run` (default), `download`, `models`, `devices`, `desktop`; CLI options override settings for one run |
| `packaging/` | PyInstaller entry, icon generator, license collector; `windows/` build script + spec; `linux/` spec, `build-deb.sh`, `build-in-container.sh` |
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
- Linux (developed in WSL2 Ubuntu 26.04 + WSLg): tests green; EDACC benchmark identical
  (WER 11.4%, RAM ~342 MB after `tune_malloc()` in cli.py — without it glibc arenas grew RAM to
  ~430 MB; settle lag 0.91 s); system-audio capture verified end to end through a PulseAudio
  null-sink monitor; `hushcap desktop` entry validated with `desktop-file-validate`; windows
  placed per monitor via `xrandr --listactivemonitors`; SIGTERM/SIGHUP shut down cleanly.
- Real Ubuntu 26.04 desktop (GNOME 50 Wayland, PipeWire 1.6, Python 3.14, sherpa-onnx 2.0.3, same
  i7-10750H, dual monitor): tests green; EDACC WER 11.6%, RAM 349 avg / 365 max MB, settle lag
  0.89 s; capture verified through a null-sink monitor and the default sink's monitor is the one
  opened; window placed on the primary monitor (XWayland honours positions, saved geometry does not
  drift), `_NET_WM_STATE_ABOVE` set/cleared by the always-on-top toggle, settings dialog stays on
  the caption bar's monitor. Fixed there: the first-run download prompt wrapped at 300 px (window
  not mapped yet) and showed a false "scrolled up" hint.
- Linux .deb (`packaging/linux/`, skill build-linux): release build in an Ubuntu 22.04 podman
  container (25 MB .deb, ~99 MB in /opt/hushcap, Depends computed, libc6 >= 2.35); apt
  install + file transcription + remove verified in clean 22.04, 24.04 and 26.04 containers; a
  native 26.04 build's frozen window/devices/capture verified on the desktop; the maintainer
  installed the 22.04 build on the real desktop and confirmed it works.
- Right-click menu on Linux: tk_popup's global grab is released on purpose; the menu closes on a
  click into the caption window (<Button-1>) or when hushcap loses focus (FocusOut on the menus).
  With the grab kept, clicks into native Wayland apps never reached it and no focus change was
  delivered (verified with a helper window), so the menu stayed open.
- Known/unresolved: once, unpacking during first-run download stalled in `hushcap.exe` and could not
  be reproduced afterwards; installs are now atomic so a stall cannot leave a broken model.

## Next: Ubuntu

- Develop and test in **WSL2 Ubuntu** (WSLg provides X11/Wayland and a PulseAudio server) or on the
  maintainer's real Ubuntu desktop (repo `.venv` there; apt: python3-venv, python3-tk,
  pulseaudio-utils, x11-apps). On GNOME Wayland `xwd -name hushcap -frame` fails (the frame is a
  `mutter-x11-frames` ARGB window): find the client window id in `xwininfo -root -tree`
  (`"hushcap": ("hushcap" "Hushcap")`) and run `xwd -id <id>`. `python -c` scripts that import
  `soundcard` crash (it reads `sys.argv[1]` for a program name): use a script file.
- WSL setup used: venv `~/.venvs/hushcap` (not in the repo: /mnt/d is slow and Windows has its own
  `.venv`), `pip install -e ".[dev]"` from `/mnt/d/GitHub/hushcap`; apt: python3-tk,
  pulseaudio-utils, x11-apps (xwd), x11-xserver-utils (xrandr), desktop-file-utils.
- Testing tricks that touch nothing of the user's: audio — `pactl load-module module-null-sink
  sink_name=hushcap_test sink_properties=device.description=hushcap-test`, play a WAV into it with
  soundcard, run `hushcap --device hushcap-test --console`, unload the module afterwards (WSLg's
  own RDP Sink would play out loud on Windows). Screenshots — `xwd -name hushcap -frame` inside
  WSL (captures only that window), converted to PNG with a small stdlib script. Stop test runs
  with `timeout -s TERM` (background jobs ignore SIGINT). Quote-heavy commands: write a script
  file instead of passing them through `wsl -- bash -lc`.
- Still to confirm by eye on real Ubuntu (needs the user, not scriptable without input injection):
  the window really stays above other apps, 90% opacity is visible, dock icon matches the
  `hushcap desktop` entry.
- Packaging decision (maintainer): a .deb for Ubuntu 22.04 and newer, built in an Ubuntu 22.04
  container. AppImage was not chosen.
