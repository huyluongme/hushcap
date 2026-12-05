# Changelog

## Unreleased

- Windows app is portable: settings, models and transcripts are kept in the app folder
  (`settings.json`, `models\`, `transcripts\`), so the folder can be moved, copied or deleted as a
  whole. Another transcript folder can still be chosen in Settings. Read-only folders (e.g.
  Program Files) fall back to the per-user folders. The build refuses to zip a folder with user data.

- Linux app: `hushcap_<version>_amd64.deb` for Ubuntu 22.04 and newer (no Python needed), with a
  `hushcap` command, menu entry and icon. Built by `packaging/linux/build-in-container.sh`.
- First-run download prompt: the text wraps to the window width (it was cut off on Linux).
- Right-click menu opened once per click (it was handled twice; on Windows the menu reappeared
  after choosing an item or dismissing it).
- Linux: the right-click menu closes when you click outside it (on the caption window or in another
  application, including native Wayland apps) instead of staying open.
- Linux: `hushcap desktop` adds a menu entry and icon for the current user (`--remove` undoes it).
- Linux: RAM stays at ~340 MB during long sessions (glibc malloc tuned at start; it used to grow
  to ~430 MB).
- Linux multi-monitor: the caption bar opens on the primary monitor instead of spanning all of
  them; the settings dialog is always placed fully on screen.
- Clean shutdown on SIGTERM / SIGHUP (logout, `kill`, closing the terminal): the transcript is
  finished and saved.
- Default transcript folder follows the real Documents folder (XDG user dirs on Linux, including
  localized names; the shell folder on Windows, e.g. when redirected to OneDrive).
- Picks an installed UI font on Linux (Ubuntu Sans, Ubuntu, Cantarell, Noto Sans, DejaVu Sans...).

## 0.1.0 — 2026-12-04

First release.

- Live captions for system audio (Linux PipeWire/PulseAudio, Windows WASAPI loopback) or microphone.
- "Show fast, then revise" engine: whole-phrase re-transcription on a background thread, settled vs
  tentative text, pause-based finalization, long-phrase splitting with left context.
- Speech recognition with NVIDIA Parakeet-TDT 110M (CC-BY-4.0) and Silero VAD (MIT) via sherpa-onnx.
- `hushcap download` with pinned SHA-256 verification and safe archive extraction.
- Caption window (Tk) and console output.
- Right-click menu: pause/resume, audio source, save transcript, clear display, always on top,
  settings, quit. Keyboard shortcuts (Space, Ctrl +/-, Ctrl+S, Ctrl+L, Ctrl+, , End, Esc).
- Settings dialog and `settings.json`: source and device, font size, lines, opacity, theme,
  window position, gray tentative words, always on top, transcripts, CPU threads.
  Command-line options override them for one run.
- Transcripts (opt-in): one file per session with wall-clock times, optional `.srt`; "Save
  transcript..." for the current session; `--save` writes `.txt` or `.srt` by extension.
- Status line (listening / paused / ● REC), scrollback with follow-on-End, remembered window
  position and size, light theme, sharp text on scaled Windows displays.
- Pausing releases the audio device; switching source or device works while running.
- `hushcap devices` lists audio devices for `--device`.
- `tools/eval_wer.py` to reproduce the accuracy benchmark.
- Windows app: `hushcap.exe` (window) and `hushcap-cli.exe` (console), built with
  `packaging/windows/build.ps1`; ships third-party license notices; no Python needed.
- First run in the window asks before downloading models; `--download` skips the question.
- Model installs are atomic (an interrupted download never leaves a half-installed model).
- WAV files are read with the standard library; the soundfile dependency was removed.
