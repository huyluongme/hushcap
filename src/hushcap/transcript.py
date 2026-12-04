"""Transcripts: finalized caption segments written to .txt (with wall-clock times) and .srt.

Only finalized text is ever written; audio is never saved.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

SRT_MIN_DURATION = 1.0  # timestamps mark word starts, so give each cue a readable minimum length


@dataclass(frozen=True)
class Segment:
    text: str
    start: float  # seconds of audio since capture started
    end: float
    wall: datetime = field(default_factory=datetime.now)  # when it was finalized


def srt_time(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def txt_line(segment: Segment) -> str:
    return f"[{segment.wall:%H:%M:%S}] {segment.text}\n"


def srt_cue(index: int, segment: Segment) -> str:
    end = max(segment.end + 0.3, segment.start + SRT_MIN_DURATION)
    return f"{index}\n{srt_time(segment.start)} --> {srt_time(end)}\n{segment.text}\n\n"


def write_segments(path: Path, segments: Iterable[Segment]) -> Path:
    """Save a whole transcript; format chosen by the extension (.srt, anything else = text)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".srt":
        content = "".join(srt_cue(i, s) for i, s in enumerate(segments, 1))
    else:
        content = "".join(txt_line(s) for s in segments)
    path.write_text(content, encoding="utf-8")
    return path


class TranscriptWriter:
    """Appends segments as they are finalized to <dir>/hushcap-<date>_<time>.txt (and .srt).

    The file is created on the first segment, so enabling it without speech leaves nothing behind."""

    def __init__(self, directory: Path, srt: bool = False, clock: Callable[[], datetime] = datetime.now):
        self.directory = Path(directory)
        self.srt = srt
        self._clock = clock
        self.path: Path | None = None
        self._count = 0

    def add(self, segment: Segment) -> None:
        if self.path is None:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.path = self.directory / f"hushcap-{self._clock():%Y-%m-%d_%H-%M-%S}.txt"
        with self.path.open("a", encoding="utf-8") as f:
            f.write(txt_line(segment))
        if self.srt:
            self._count += 1
            with self.path.with_suffix(".srt").open("a", encoding="utf-8") as f:
                f.write(srt_cue(self._count, segment))
