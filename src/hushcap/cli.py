"""Command line interface: `hushcap [run]`, `hushcap download`, `hushcap models`."""

from __future__ import annotations

import argparse
import queue
import sys
import threading
from pathlib import Path

from hushcap import __version__
from hushcap.engine import CaptionEngine, EngineConfig
from hushcap.models import MODELS, RECOGNIZER, REQUIRED, download, load_offline, load_vad, missing_models, models_dir

COMMANDS = ("run", "download", "models")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hushcap", description="Private, offline live captions for your desktop audio. "
                                    "Run without a command to start captioning.")
    parser.add_argument("--version", action="version", version=f"hushcap {__version__}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--models-dir", type=Path, default=None,
                        help="model directory (default: $HUSHCAP_MODELS or the per-user data dir)")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", parents=[common], help="show live captions (default command)")
    src = run.add_mutually_exclusive_group()
    src.add_argument("--mic", action="store_true", help="caption the microphone instead of system audio")
    src.add_argument("--file", type=Path, help="replay an audio file in real time (testing; nothing is played)")
    run.add_argument("--console", action="store_true", help="print captions in the terminal instead of a window")
    run.add_argument("--threads", type=int, default=2, help="CPU threads for speech recognition (default 2)")
    run.add_argument("--font-size", type=int, default=18)
    run.add_argument("--opacity", type=float, default=0.88)
    run.add_argument("--save", type=Path, help="write the final transcript to this file on exit")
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
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in (*COMMANDS, "-h", "--help", "--version"):
        argv.insert(0, "run")  # `hushcap --mic` == `hushcap run --mic`
    args = build_parser().parse_args(argv)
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


def cmd_run(args: argparse.Namespace, root: Path) -> int:
    missing = missing_models(root)
    if missing and args.console and not args.download:
        print(f"missing models: {', '.join(m.key for m in missing)}\nrun:  hushcap download", file=sys.stderr)
        return 2

    messages: queue.Queue = queue.Queue()
    stop = threading.Event()
    consent = threading.Event()  # the window sets it when the user agrees to download models
    config = EngineConfig(max_phrase=args.max_phrase, context=args.context, step=args.step)
    worker = threading.Thread(target=_capture, args=(args, root, config, messages, stop, consent), daemon=True)
    worker.start()

    from hushcap import ui

    if args.console:
        code = ui.run_console(messages, stop)
    else:
        code = ui.run_window(messages, stop, consent, font_size=args.font_size, opacity=args.opacity)
    stop.set()
    worker.join(timeout=5)
    return code


def _download_with_consent(root: Path, messages: queue.Queue, stop: threading.Event,
                           consent: threading.Event, ask: bool = True) -> bool:
    """First run in the window: ask before touching the network. Returns False if the user quit."""
    missing = missing_models(root)
    if not missing:
        return True
    if ask:
        total = sum(m.size_mb for m in missing)
        names = "; ".join(f"{m.title.split(' (')[0]} ({m.license.split(',')[0]})" for m in missing)
        messages.put(("need_models",
                      f"hushcap needs to download its speech models once ({total} MB from GitHub). "
                      f"After that it works fully offline.\nModels: {names}.\nSaved to: {root}"))
        consent.wait()
        if stop.is_set():
            return False
    for spec in missing:
        download(spec, root, progress=lambda line: messages.put(("status", line.strip())))
    return True


def _capture(args, root: Path, config: EngineConfig, messages: queue.Queue, stop: threading.Event,
             consent: threading.Event) -> None:
    """Capture thread: (first run: download models), load models, pump audio into the engine."""
    engine = None
    try:
        from hushcap import audio

        if not _download_with_consent(root, messages, stop, consent, ask=not args.download):
            return
        messages.put(("status", "loading models..."))
        recognizer = load_offline(MODELS[RECOGNIZER], root, args.threads)
        engine = CaptionEngine(recognizer, load_vad(root), config=config,
                               on_update=lambda c: messages.put(("caption", c)))
        if args.file:
            source = audio.file_replay(args.file)
        else:
            source = audio.microphone() if args.mic else audio.system_audio()
        messages.put(("status", f"listening to {source.name}..."))
        sampler = _MemorySampler() if args.debug else None
        for chunk in source:
            if stop.is_set():
                break
            engine.process(chunk)
            if sampler:
                sampler.sample(engine.now)
        engine.flush()
        if args.save:
            args.save.write_text(engine.transcript + "\n", encoding="utf-8")
        if args.debug:
            print(f"\n[hushcap] {engine.stats.summary(engine.now)}", file=sys.stderr)
            if sampler:
                print(f"[hushcap] {sampler.summary()}", file=sys.stderr)
        messages.put(("done", None))
    except Exception as e:  # report instead of dying silently in a thread
        messages.put(("error", f"{type(e).__name__}: {e}"))
    finally:
        if engine:
            engine.close()


class _MemorySampler:
    """Resident memory once per second of audio (needs psutil: pip install hushcap[stats])."""

    def __init__(self) -> None:
        try:
            import psutil
            self._proc = psutil.Process()
        except ImportError:
            self._proc = None
        self._values: list[float] = []
        self._next = 0.0

    def sample(self, now: float) -> None:
        if self._proc and now >= self._next:
            self._values.append(self._proc.memory_info().rss / 2**20)
            self._next = now + 1.0

    def summary(self) -> str:
        if not self._values:
            return "memory: install psutil for memory statistics"
        avg = sum(self._values) / len(self._values)
        return f"memory while running: avg {avg:.0f} MB, max {max(self._values):.0f} MB"
