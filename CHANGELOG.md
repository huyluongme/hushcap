# Changelog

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
