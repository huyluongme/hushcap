"""The capture session: a background thread that owns the audio source, the engine and the transcript.

Messages to the UI (a queue):
    ("status", str)           progress text: loading, downloading...
    ("need_models", str)      ask the user to allow the model download (UI answers via the consent event)
    ("state", State)          listening / paused, source name, transcript file
    ("caption", Caption)      not-yet-final text shown after the finalized history
    ("final", Segment)        one finalized segment
    ("error", str)
    ("done", None)            input ended (file replay) or the session was stopped

Commands from the UI (`send()`):
    ("pause",) ("resume",) ("toggle_pause",) ("source", kind, device)
    ("transcripts", enabled, directory, srt) ("stop",)
"""

from __future__ import annotations

import queue
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import NamedTuple

from hushcap.audio import AudioSource
from hushcap.engine import CaptionEngine, EngineConfig
from hushcap.transcript import Segment, TranscriptWriter, write_segments


@dataclass
class SessionOptions:
    source: str = "system"  # "system" or "microphone"
    device: str = ""  # "" = default device
    file: Path | None = None  # replay a WAV file instead of capturing
    save_transcripts: bool = False
    transcript_dir: Path | None = None
    write_srt: bool = False
    save_on_exit: Path | None = None  # --save: whole transcript written when the session ends
    debug: bool = False


class State(NamedTuple):
    listening: bool
    paused: bool
    source: str  # human-readable source name
    recording: bool  # writing a transcript file
    transcript: str  # transcript file (or its folder until the first segment is written)


class CaptureSession(threading.Thread):
    def __init__(self, options: SessionOptions, messages: queue.Queue,
                 prepare: Callable[[CaptureSession], tuple | None],
                 open_source: Callable[[str, str], AudioSource],
                 open_file: Callable[[Path], AudioSource],
                 config: EngineConfig | None = None):
        """`prepare(session)` returns (recognizer, vad), or None if the user quit (e.g. declined the
        model download). `open_source(kind, device)` / `open_file(path)` return audio sources."""
        super().__init__(daemon=True, name="hushcap-capture")
        self.options = replace(options)
        self.messages = messages
        self.commands: queue.Queue = queue.Queue()
        self.stop_event = threading.Event()
        self.segments: list[Segment] = []
        self.engine: CaptionEngine | None = None
        self._prepare, self._open_source, self._open_file = prepare, open_source, open_file
        self._config = config or EngineConfig()
        self._paused = False
        self._restart = False
        self._source: AudioSource | None = None
        self._source_name = ""
        self._writer: TranscriptWriter | None = None
        self._set_writer(options.save_transcripts, options.transcript_dir, options.write_srt)

    # --- control (any thread) ---------------------------------------------------------------------

    def send(self, *command) -> None:
        self.commands.put(command)

    def stop(self) -> None:
        self.stop_event.set()
        self.commands.put(("stop",))  # wakes the thread if it is paused

    # --- thread ------------------------------------------------------------------------------------

    def run(self) -> None:
        sampler = _MemorySampler() if self.options.debug else None
        try:
            parts = self._prepare(self)
            if parts is None or self.stop_event.is_set():
                self.messages.put(("done", None))
                return
            recognizer, vad = parts
            self.engine = CaptionEngine(recognizer, vad, config=self._config,
                                        on_update=lambda c: self.messages.put(("caption", c)),
                                        on_final=self._on_final)
            self._loop(self.engine, sampler)
            self.engine.flush()
            if self.options.save_on_exit:
                write_segments(self.options.save_on_exit, self.segments)
            if self.options.debug:
                print(f"\n[hushcap] {self.engine.stats.summary(self.engine.now)}", file=sys.stderr)
                if sampler:
                    print(f"[hushcap] {sampler.summary()}", file=sys.stderr)
            self.messages.put(("done", None))
        except Exception as e:  # report instead of dying silently in a thread
            self.messages.put(("error", f"{type(e).__name__}: {e}"))
        finally:
            self._close_source()
            if self.engine:
                self.engine.close()

    def _loop(self, engine: CaptionEngine, sampler: _MemorySampler | None) -> None:
        while not self.stop_event.is_set():
            if self._paused:
                self._publish()
                self._handle(self.commands.get())  # block until told otherwise
                continue
            if self._source is None:
                try:
                    self._source = (self._open_file(self.options.file) if self.options.file
                                    else self._open_source(self.options.source, self.options.device))
                except Exception as e:
                    self.messages.put(("error", f"cannot open audio source: {e}"))
                    self._paused = True
                    continue
                self._source_name = self._source.name
            self._restart = False
            self._publish()
            interrupted = False
            for chunk in self._source:
                engine.process(chunk)
                if sampler:
                    sampler.sample(engine.now)
                if self._drain_commands():
                    interrupted = True
                    break
            engine.flush()  # finalize the phrase at every pause / switch / end
            if not interrupted:  # the source ended (file replay finished)
                return
            if self._restart or self.stop_event.is_set() or not self.options.file:
                self._close_source()  # release the device; a paused file replay resumes where it was

    def _drain_commands(self) -> bool:
        """Handle queued commands; True if the capture loop has to stop iterating the source."""
        while True:
            try:
                command = self.commands.get_nowait()
            except queue.Empty:
                return self._paused or self._restart or self.stop_event.is_set()
            self._handle(command)

    def _handle(self, command: tuple) -> None:
        name = command[0]
        if name == "pause":
            self._paused = True
        elif name == "resume":
            self._paused = False
        elif name == "toggle_pause":
            self._paused = not self._paused
        elif name == "source":
            _, kind, device = command
            if (kind, device) != (self.options.source, self.options.device):
                self.options.source, self.options.device = kind, device
                self._restart = not self.options.file
        elif name == "transcripts":
            _, enabled, directory, srt = command
            self._set_writer(enabled, directory, srt)
            self._publish()
        elif name == "stop":
            self.stop_event.set()

    # --- helpers -----------------------------------------------------------------------------------

    def _set_writer(self, enabled: bool, directory: Path | None, srt: bool) -> None:
        if not enabled or directory is None:
            self._writer = None
        elif not (self._writer and self._writer.directory == Path(directory) and self._writer.srt == srt):
            self._writer = TranscriptWriter(Path(directory), srt=srt)

    def _on_final(self, text: str, start: float, end: float) -> None:
        segment = Segment(text, start, end)
        self.segments.append(segment)
        if self._writer:
            first = self._writer.path is None
            try:
                self._writer.add(segment)
            except OSError as e:
                self._writer = None
                self.messages.put(("error", f"cannot write transcript: {e}"))
            if first:
                self._publish()
        self.messages.put(("final", segment))

    def _publish(self) -> None:
        writer = self._writer
        transcript = str(writer.path or writer.directory) if writer else ""
        listening = not self._paused and self._source is not None
        self.messages.put(("state", State(listening, self._paused, self._source_name, bool(writer), transcript)))

    def _close_source(self) -> None:
        if self._source is not None:
            self._source.close()
            self._source = None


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
