# Changelog

## 0.1.0 — 2026-12-05

First release.

### Captions

- Live captions for what the computer plays (Windows WASAPI loopback, Linux PipeWire/PulseAudio
  monitor) or for a microphone.
- "Show fast, then revise" engine: the open phrase is re-transcribed on a background thread several
  times per second; settled text in white, the newest words in gray; pause-based finalization and
  long-phrase splitting with left context.
- Speech recognition with NVIDIA Parakeet-TDT 110M (CC-BY-4.0) and Silero VAD (MIT) via sherpa-onnx,
  on the CPU. ~11% WER on Indian-accented English (EDACC), ~340 MB RAM, ~1 s settle lag.
- Fully offline after a one-time model download (~110 MB) that asks first and is verified against
  pinned SHA-256 hashes; installs are atomic. `--download` skips the question for scripts.

### Window

- Always-on-top caption bar with a right-click menu: pause/resume (releases the audio device),
  audio source, save transcript, clear display, always on top, settings, quit.
- Keyboard shortcuts: Space, Ctrl +/-, Ctrl+S, Ctrl+L, Ctrl+, , End, Esc.
- Settings dialog (`settings.json`): source and device, font size, lines, opacity, light/dark theme,
  window position, gray tentative words, always on top, transcripts, CPU threads. Command-line
  options override them for one run.
- Status line (listening / paused / ● REC), scrollback, remembered window position and size,
  opens on the primary monitor, sharp text on scaled Windows displays.

### Transcripts

- Opt-in: one file per session with wall-clock times, optional `.srt` subtitles; only finalized
  text, never audio. "Save transcript..." saves the current session; `--save` writes `.txt` or
  `.srt` when hushcap exits.
- Finished and saved on a clean shutdown, including SIGTERM / SIGHUP (logout, `kill`).

### Windows app

- `hushcap-0.1.0-windows-x64.zip`: `hushcap.exe` (window) and `hushcap-cli.exe` (command line),
  no Python needed.
- Portable: settings, models and transcripts are kept in the app folder (`settings.json`,
  `models\`, `transcripts\`); another transcript folder can be chosen in Settings. Read-only
  folders (e.g. Program Files) fall back to the per-user folders.

### Ubuntu app

- `hushcap_0.1.0_amd64.deb` for Ubuntu 22.04 and newer, no Python needed: installs to
  `/opt/hushcap` with a `hushcap` command, a menu entry and an icon. Depends on the distribution's
  system libraries instead of bundling them.
- `hushcap desktop` adds a menu entry for pip/pipx installs (`--remove` undoes it).
- glibc memory tuning keeps RAM steady during long sessions.

### Command line and tools

- `hushcap [run]`, `download`, `models`, `devices`, `desktop`; `--console` prints captions in the
  terminal, `--file` replays a WAV in real time.
- `tools/eval_wer.py` reproduces the accuracy benchmark.
- Release builds: `packaging/windows/build.ps1` and `packaging/linux/build-in-container.sh`; both
  ship the license texts of every bundled component.
