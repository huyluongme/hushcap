# hushcap

**Private, offline live captions for your desktop audio — on Linux and Windows.**

hushcap puts a caption bar on top of your screen and transcribes whatever your computer is playing
(meetings, videos, calls) or your microphone. Everything runs on your machine: after a one-time model
download it never touches the network, so meeting audio and transcripts stay with you.

Words appear as they are spoken and are revised as more context arrives, and it copes well with
accented English.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ Thanks everyone for joining. Before we start, a quick update on the release: the │
│ build passed this morning, so we can ship on Friday if the review goes well. Any │
│ questions before we move                                                         │
└──────────────────────────────────────────────────────────────────────────────────┘
  white = settled text · gray ("Any questions before we move") = newest words, still being revised
```

## Features

- **Offline and private** — no account, no cloud, no telemetry. Zero network connections while captioning.
- **Live** — new words appear within about half a second; settled text ~1 s behind the speaker.
- **Accurate** — NVIDIA Parakeet-TDT 110M speech recognition with punctuation and capitalization.
- **Light** — ~340 MB RAM, CPU only, no GPU needed.
- **System audio or microphone** — PipeWire/PulseAudio monitor on Linux, WASAPI loopback on Windows.
- **Verified downloads** — models are checked against pinned SHA-256 hashes before they are installed.
- **Open licenses only** — MIT code; models under CC-BY-4.0 and MIT (see [Licenses](#licenses)).

## Install

### Windows app (no Python needed)

1. Download `hushcap-<version>-windows-x64.zip` from
   [Releases](https://github.com/huyluongme/hushcap/releases) and unzip it anywhere.
2. Run **`hushcap.exe`**. On first launch it asks before downloading its speech models (~110 MB);
   after that it works offline.

The app is **portable**: it keeps everything in its own folder, so you can move or copy the folder
(e.g. to a USB stick) and delete it to remove hushcap completely.

```
hushcap\
  hushcap.exe, hushcap-cli.exe, _internal\, licenses\
  settings.json      your settings
  models\            speech models (downloaded on first run)
  transcripts\       saved transcripts (default; you can choose any folder in Settings)
```

To update, extract the new zip over the old folder: your settings, models and transcripts stay. If
the folder is not writable (for example inside `C:\Program Files`), hushcap uses the per-user
folders instead (`%APPDATA%\hushcap`, `%LOCALAPPDATA%\hushcap\models`, `Documents\hushcap`).

The app is not code-signed yet, so Windows SmartScreen may warn on first launch:
choose *More info → Run anyway*. You can check the download against the `.sha256` file published
with each release. `hushcap-cli.exe` in the same folder is the command-line version
(`hushcap-cli --help`).

### Ubuntu app (.deb, no Python needed)

1. Download `hushcap_<version>_amd64.deb` from
   [Releases](https://github.com/huyluongme/hushcap/releases) (Ubuntu 22.04 or newer, 64-bit x86).
2. Open it with *App Center* / *Software Install*, or run
   `sudo apt install ./hushcap_<version>_amd64.deb`.
3. Start **hushcap** from the application menu (or run `hushcap` in a terminal). On first launch it
   asks before downloading its speech models (~110 MB) into `~/.local/share/hushcap`; after that it
   works offline.

The app is installed in `/opt/hushcap` with a `hushcap` command, a menu entry and an icon. Remove it
with `sudo apt remove hushcap` (the downloaded models stay in `~/.local/share/hushcap/models` until
you delete them). Check the download against the `.sha256` file published with each release.

### Ubuntu / Debian with pipx

```bash
sudo apt install pipx python3-tk libpulse0
pipx install git+https://github.com/huyluongme/hushcap
hushcap download        # one-time, ~110 MB, verified with SHA-256
hushcap desktop         # optional: add hushcap to the application menu
hushcap                 # start captioning system audio
```

`hushcap desktop` installs a menu entry and icon for your user only (`~/.local/share`);
`hushcap desktop --remove` takes them away again. Works with PipeWire (Ubuntu 22.10 and later) and
PulseAudio.

### From source with Python (Windows / Linux)

```powershell
pip install git+https://github.com/huyluongme/hushcap   # or: pipx install ...
hushcap download
hushcap
```

Requires Python 3.9 or newer.

## Usage

Start `hushcap` (or `hushcap.exe`) and **right-click the caption bar** for everything else:
pause, audio source, saving transcripts, clearing the display, always-on-top, settings and quit.

| Key | Action |
|---|---|
| Space | pause / resume (pausing releases the audio device) |
| Ctrl + / Ctrl − | larger / smaller text |
| Ctrl+S | save the transcript of this session (.txt with times, or .srt) |
| Ctrl+L | clear the display (transcripts are not affected) |
| Ctrl+, | settings |
| End | scroll back to the newest captions after reading older ones |
| Esc | quit |

The status line at the bottom shows what hushcap is listening to, whether it is paused, and
**● REC** while a transcript is being written.

### Settings

Right-click → *Settings…* lets you choose the audio source and device, font size, number of lines,
opacity, light/dark theme, where a new window opens, whether to show the still-changing gray words,
always-on-top, transcript saving and CPU threads. They are stored in `settings.json`: next to
`hushcap.exe` for the Windows app, in `~/.config/hushcap` on Linux and `%APPDATA%\hushcap` for a
Python install on Windows (`hushcap --help` prints the path).
The window also remembers its last position and size.

### Transcripts

Off by default. When *Save transcripts automatically* is on, every session gets its own file in
the transcript folder — `transcripts` next to `hushcap.exe` for the Windows app, `Documents/hushcap`
otherwise; choose any other folder in Settings — e.g. `hushcap-2026-12-04_14-30-05.txt`:

```
[14:30:05] Thanks everyone for joining.
[14:30:09] Before we start, a quick update on the release.
```

Optionally a matching `.srt` subtitle file is written too. Only finalized captions are saved —
never audio. Recording a conversation may require the consent of the people in it.

### Command line

```bash
hushcap                       # caption what the computer is playing
hushcap --mic                 # caption the microphone
hushcap devices               # list audio devices; then: hushcap --device "<name>"
hushcap --console             # print captions in the terminal instead of a window
hushcap --save meeting.srt    # write the whole transcript when hushcap exits (.txt or .srt)
hushcap models                # show models, licenses and install status
hushcap desktop               # Linux: add a menu entry (--remove to undo)
hushcap --download            # first run: download models without asking (for shortcuts/scripts)
hushcap --help
```

Command-line options override the saved settings for that run only. With the Windows app, use
`hushcap-cli.exe` for these options, or add them to a shortcut to `hushcap.exe`.

## How it works

```
system audio / mic ──► 100 ms chunks ──► Silero VAD (speech or pause?)
                                      └─► open-phrase buffer ──► Parakeet-TDT 110M on a background thread
                                                                 re-transcribes the whole phrase every ~0.25 s
   words older than 0.5 s ──► settled (white)        newest words ──► tentative (gray)
   pause ≥ 0.6 s ──► one final pass, phrase committed
   phrase > 6 s  ──► split at a word boundary, 1.5 s of left context kept
```

Re-transcribing the whole open phrase (instead of short chunks) keeps accuracy close to offline
transcription while still updating several times per second. Recognition runs on its own thread, so
audio capture never stalls. Inference uses [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)
(ONNX Runtime) on the CPU.

## Accuracy and resources

Measured on 27 utterances (569 words, 3 speakers) of Indian-accented conversational English from the
[EDACC](https://groups.inf.ed.ac.uk/edacc/) test set, replayed in real time on an Intel i7-10750H
(same results on Windows 11 and Ubuntu):

| Word error rate | RAM while running | Settled text behind speaker |
|---|---|---|
| ~11% | ~340 MB (model loading briefly peaks at ~470 MB) | ~1 s |

The sample is small, so treat the numbers as indicative. Reproduce them with
`python tools/eval_wer.py` (it downloads the EDACC clips; they are not part of this repository).

## Privacy

- Audio is processed in memory; only the last few seconds are kept, and nothing is written to disk
  unless you pass `--save`.
- The only network access is `hushcap download`. The application code and sherpa-onnx contain no
  networking code, and a capture session shows no TCP/UDP connections.
- For a hard guarantee, run it without network access, e.g. `firejail --net=none hushcap`.
- The caption window is a normal window: it will be visible if you share your whole screen.

## Troubleshooting

- **No captions on Linux** — hushcap listens to the monitor of the *default* output device. Check
  that the audio you want plays through it (`pavucontrol` → Output Devices).
- **Window not on top under GNOME Wayland** — Wayland does not let apps raise themselves; right-click
  the title bar (or Alt+Space) and choose *Always on Top*.
- **Too slow on an old CPU** — try `--threads 4`.
- **Where are the models?** — `hushcap models` prints the directory; override it with
  `HUSHCAP_MODELS` or `--models-dir`.

## Development

```bash
git clone https://github.com/huyluongme/hushcap && cd hushcap
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && pytest
```

The engine tests use synthetic audio and a fake recognizer, so they need no models.

| Module | Responsibility |
|---|---|
| `hushcap/engine.py` | phrase tracking, re-transcription, splitting, settled vs tentative text |
| `hushcap/models.py` | model registry, verified download, loading |
| `hushcap/audio.py` | system audio, microphone and file sources |
| `hushcap/text.py` | token → word grouping and text stitching helpers |
| `hushcap/app.py` | capture session thread: source, pause/resume, switching, transcripts |
| `hushcap/settings.py` | settings file (validated, atomic writes) |
| `hushcap/transcript.py` | .txt / .srt transcript writing |
| `hushcap/ui.py` | caption window (Tk: menu, settings dialog, status line, scrollback) and console output |
| `hushcap/desktop.py` | Linux application-menu entry (`hushcap desktop`) |
| `hushcap/cli.py` | command line interface |

Contributions that add models must use a well-known open license, checked on the original upstream
checkpoint (not only on the converted copy).

### Building the Windows app

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
# or choose the interpreter (python.org Python 3.9+ 64-bit recommended):
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 -Python C:\Path\To\python.exe
```

The script creates a clean build environment (`.venv-build`), bundles the app with the pinned
PyInstaller version (`packaging/windows/hushcap.spec`), copies the license texts of every bundled
component (`packaging/collect_licenses.py`), runs a smoke test and writes:

- `dist\hushcap\` — `hushcap.exe` (window app), `hushcap-cli.exe` (console), `THIRD_PARTY_NOTICES.txt`, `licenses\`
- `dist\hushcap-<version>-windows-x64.zip` and its `.sha256` — attach both to a GitHub release

The bundle is ~87 MB unpacked (~38 MB zipped). Models are never bundled.
The icon is drawn by `packaging/make_icon.py`.

### Building the Linux .deb

```bash
sudo apt install podman                      # once
packaging/linux/build-in-container.sh        # release build, inside Ubuntu 22.04
packaging/linux/build-deb.sh                 # quick build with this machine's python3
```

`build-deb.sh` bundles the app with PyInstaller (`packaging/linux/hushcap.spec`) into `/opt/hushcap`,
collects the license texts, relinks the ALSA library vendored by sherpa-onnx to the system one, works
out the package dependencies from the libraries the bundle links to, and writes
`dist/hushcap_<version>_amd64.deb` and its `.sha256`. System libraries (X11, fonts, PulseAudio,
ALSA, OpenSSL, ...) are not bundled; the package depends on the distribution's instead. A .deb only
installs on the Ubuntu release it was built on and newer ones (glibc), hence the 22.04 container
for releases. It needs python3 with venv and tkinter, binutils and fakeroot when run directly.

## Licenses

hushcap's source code is released under the [MIT License](LICENSE). The Windows app and the Linux
.deb additionally bundle Python, sherpa-onnx, ONNX Runtime, numpy, soundcard and Tcl/Tk (all
permissively licensed); their notices ship in `THIRD_PARTY_NOTICES.txt` and the `licenses` folder of
every release (`/opt/hushcap` for the .deb).

The models are **not** included in this repository. `hushcap download` fetches them from the
[sherpa-onnx releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models); each keeps its
original license:

| Component | License | Source |
|---|---|---|
| Parakeet-TDT 110M speech recognition model | CC-BY-4.0 | [NVIDIA, nvidia/parakeet-tdt_ctc-110m](https://huggingface.co/nvidia/parakeet-tdt_ctc-110m), ONNX conversion by sherpa-onnx |
| Silero VAD model | MIT | [snakers4/silero-vad](https://github.com/snakers4/silero-vad) |
| sherpa-onnx (installed by pip) | Apache-2.0 | [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) |
| numpy, soundcard (installed by pip) | BSD-3-Clause | PyPI |

Speech recognition model: *Parakeet-TDT-CTC 110M* by NVIDIA, licensed under
[CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/). The evaluation tool downloads
[EDACC](https://groups.inf.ed.ac.uk/edacc/) (University of Edinburgh, CC-BY-SA) at run time;
no data from it is stored in this repository.
