# Changelog

## 0.1.0 — 2026-12-04

First release.

- Live captions for system audio (Linux PipeWire/PulseAudio, Windows WASAPI loopback) or microphone.
- "Show fast, then revise" engine: whole-phrase re-transcription on a background thread, settled vs
  tentative text, pause-based finalization, long-phrase splitting with left context.
- Speech recognition with NVIDIA Parakeet-TDT 110M (CC-BY-4.0) and Silero VAD (MIT) via sherpa-onnx.
- `hushcap download` with pinned SHA-256 verification and safe archive extraction.
- Caption window (Tk) and console output; `--save` transcript.
- `tools/eval_wer.py` to reproduce the accuracy benchmark.
- Windows app: `hushcap.exe` (window) and `hushcap-cli.exe` (console), built with
  `packaging/windows/build.ps1`; ships third-party license notices; no Python needed.
- First run in the window asks before downloading models; `--download` skips the question.
- Model installs are atomic (an interrupted download never leaves a half-installed model).
- WAV files are read with the standard library; the soundfile dependency was removed.
