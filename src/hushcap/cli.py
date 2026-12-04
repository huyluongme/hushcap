"""Command line interface: `hushcap [run]`, `download`, `models`, `devices`, `desktop`."""

from __future__ import annotations

import argparse
import contextlib
import queue
import sys
import threading
from dataclasses import replace
from pathlib import Path

from hushcap import __version__
from hushcap import settings as settings_store
from hushcap.app import CaptureSession, SessionOptions
from hushcap.engine import EngineConfig
from hushcap.models import MODELS, RECOGNIZER, REQUIRED, download, load_offline, load_vad, missing_models, models_dir

COMMANDS = ("run", "download", "models", "devices", "desktop")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hushcap", description="Private, offline live captions for your desktop audio. "
                                    "Run without a command to start captioning.",
        epilog=f"Settings file: {settings_store.settings_path()} (edit them in the window: right-click > Settings)")
    parser.add_argument("--version", action="version", version=f"hushcap {__version__}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--models-dir", type=Path, default=None,
                        help="model directory (default: $HUSHCAP_MODELS or the per-user data dir)")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", parents=[common], help="show live captions (default command)",
                         description="Options given here override the saved settings for this run only.")
    src = run.add_mutually_exclusive_group()
    src.add_argument("--mic", action="store_true", help="caption the microphone instead of system audio")
    src.add_argument("--file", type=Path, help="replay a WAV file in real time (testing; nothing is played)")
    run.add_argument("--device", help="audio device name (see `hushcap devices`)")
    run.add_argument("--console", action="store_true", help="print captions in the terminal instead of a window")
    run.add_argument("--threads", type=int, help="CPU threads for speech recognition")
    run.add_argument("--font-size", type=int)
    run.add_argument("--opacity", type=float)
    run.add_argument("--save", type=Path, help="write the whole transcript to this file on exit (.txt or .srt)")
    run.add_argument("--download", action="store_true",
                     help="download missing models without asking first (for shortcuts and scripts)")
    run.add_argument("--debug", action="store_true", help="print timing and memory statistics on exit")
    tuning = run.add_argument_group("tuning")
    defaults = EngineConfig()
    tuning.add_argument("--max-phrase", type=float, default=defaults.max_phrase,
                        help="split phrases longer than this many seconds (lower = less RAM)")
    tuning.add_argument("--context", type=float, default=defaults.context,
                        help="seconds of left context kept after a split")
    tuning.add_argument("--step", type=float, default=defaults.step,
                        help="re-transcribe interval in seconds (lower = smoother, more CPU)")

    sub.add_parser("download", parents=[common], help="download and verify the models (one-time, ~110 MB)")
    sub.add_parser("models", parents=[common], help="show models, licenses and install status")
    sub.add_parser("devices", help="list audio devices usable with --device")
    desktop = sub.add_parser("desktop", help="Linux: add hushcap to the application menu (per user)")
    desktop.add_argument("--remove", action="store_true", help="remove the menu entry and icon again")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in (*COMMANDS, "-h", "--help", "--version"):
        argv.insert(0, "run")  # `hushcap --mic` == `hushcap run --mic`
    args = build_parser().parse_args(argv)
    if args.command == "devices":
        return cmd_devices()
    if args.command == "desktop":
        return cmd_desktop(args.remove)
    root = args.models_dir or models_dir()
    if args.command == "download":
        return cmd_download(root)
    if args.command == "models":
        return cmd_models(root)
    return cmd_run(args, root)


def cmd_models(root: Path) -> int:
    print(f"model directory: {root}\n")
    for key in REQUIRED:
        spec = MODELS[key]
        status = "installed" if spec.is_installed(root) else "not installed"
        print(f"  {spec.key:14s} {spec.size_mb:4d} MB  {status:13s} {spec.title}\n"
              f"  {'':14s} license: {spec.license}")
    return 0


def cmd_download(root: Path) -> int:
    todo = missing_models(root)
    if not todo:
        print(f"all models are already installed in {root}")
        return 0
    print(f"downloading to {root}")
    for spec in todo:
        print(f"- {spec.title} ({spec.size_mb} MB), license: {spec.license}")
        download(spec, root)
    print("done - models verified (SHA-256). From now on hushcap needs no network.")
    return 0


def cmd_devices() -> int:
    from hushcap.audio import list_devices

    for kind, title in (("system", "Output devices (caption what they play)"), ("microphone", "Microphones")):
        print(f"{title}:")
        for name in list_devices(kind):
            print(f"  {name}")
    print('\nuse:  hushcap --device "<name>"   (add --mic for a microphone)')
    return 0


def cmd_desktop(remove: bool) -> int:
    if sys.platform in ("win32", "darwin"):
        print("hushcap desktop is for Linux desktops (freedesktop menu entries).", file=sys.stderr)
        return 2
    from hushcap import desktop

    if remove:
        removed = desktop.uninstall()
        for path in removed:
            print(f"removed {path}")
        if not removed:
            print("no menu entry was installed")
        return 0
    command = desktop.launch_command()
    entry = desktop.install(command)
    print(f"added hushcap to the application menu: {entry}")
    print(f"  starts: {desktop.describe(command)}")
    print("remove it with:  hushcap desktop --remove")
    return 0


def effective_settings(args: argparse.Namespace) -> settings_store.Settings:
    """Saved settings with this run's command-line overrides applied (not saved)."""
    s = settings_store.load()
    overrides = {
        "source": "microphone" if args.mic else None,
        "device": args.device,
        "threads": args.threads,
        "font_size": args.font_size,
        "opacity": args.opacity,
    }
    return replace(s, **{k: v for k, v in overrides.items() if v is not None}).validated()


def tune_malloc() -> bool:
    """glibc only: fewer malloc arenas and returning freed memory to the OS sooner.

    Every decode pass allocates and frees tens of MB of tensors on worker threads. With glibc's
    defaults (one arena per thread, adaptive trim/mmap thresholds) the freed memory stays in the
    process, and RAM grew from ~350 to ~430 MB over a 4-minute benchmark; with these settings it
    stays at ~340 MB with the same speed. Must run before the recognizer starts its threads."""
    if not sys.platform.startswith("linux"):
        return False
    try:
        import ctypes

        mallopt = ctypes.CDLL("libc.so.6").mallopt
    except (OSError, AttributeError):  # not glibc (e.g. musl)
        return False
    m_trim_threshold, m_mmap_threshold, m_arena_max = -1, -3, -8
    return all(mallopt(param, value) == 1 for param, value in (
        (m_arena_max, 2), (m_trim_threshold, 1 << 20), (m_mmap_threshold, 1 << 20)))


def cmd_run(args: argparse.Namespace, root: Path) -> int:
    tune_malloc()
    missing = missing_models(root)
    if missing and args.console and not args.download:
        print(f"missing models: {', '.join(m.key for m in missing)}\nrun:  hushcap download", file=sys.stderr)
        return 2

    settings = effective_settings(args)
    messages: queue.Queue = queue.Queue()
    consent = threading.Event()  # the window sets it when the user agrees to download models
    options = SessionOptions(
        source=settings.source, device=settings.device, file=args.file,
        save_transcripts=settings.save_transcripts, transcript_dir=settings.transcript_path(),
        write_srt=settings.write_srt, save_on_exit=args.save, debug=args.debug)
    config = EngineConfig(max_phrase=args.max_phrase, context=args.context, step=args.step)

    from hushcap import audio

    def prepare(session: CaptureSession):
        if not _download_with_consent(root, session, consent, ask=not args.download):
            return None
        session.messages.put(("status", "loading models..."))
        return load_offline(MODELS[RECOGNIZER], root, settings.threads), load_vad(root)

    session = CaptureSession(options, messages, prepare=prepare, open_source=audio.open_source,
                             open_file=audio.file_replay, config=config)
    session.start()

    from hushcap import ui

    if args.console:
        _on_terminate(lambda: _raise(KeyboardInterrupt()))
        code = ui.run_console(session, messages)
    else:
        window = ui.CaptionWindow(session, messages, settings, consent)
        _on_terminate(lambda: window.root.after_idle(window.close))
        code = window.run()
    session.stop()
    session.join(timeout=10)
    return code


def _raise(error: BaseException):
    raise error


def _on_terminate(callback) -> None:
    """Shut down cleanly (finish and save the transcript) on SIGTERM / SIGHUP - logout, shutdown,
    `kill`, closing the terminal - and on Ctrl+C in the window mode."""
    import signal

    def handler(_signum, _frame):
        with contextlib.suppress(Exception):  # e.g. the window is already gone: shutdown is under way
            callback()

    for name in ("SIGTERM", "SIGHUP", "SIGINT"):
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, handler)


def _download_with_consent(root: Path, session: CaptureSession, consent: threading.Event, ask: bool = True) -> bool:
    """First run in the window: ask before touching the network. Returns False if the user quit."""
    missing = missing_models(root)
    if not missing:
        return True
    if ask:
        total = sum(m.size_mb for m in missing)
        names = "; ".join(f"{m.title.split(' (')[0]} ({m.license.split(',')[0]})" for m in missing)
        session.messages.put(("need_models",
                              f"hushcap needs to download its speech models once ({total} MB from GitHub). "
                              f"After that it works fully offline.\nModels: {names}.\nSaved to: {root}"))
        consent.wait()
        if session.stop_event.is_set():
            return False
    for spec in missing:
        download(spec, root, progress=lambda line: session.messages.put(("status", line.strip())))
    return True
