"""The captioning engine: "show fast, then revise".

* Audio of the *open phrase* is kept in a buffer. The recognizer re-transcribes the whole phrase on a
  background thread every ~0.25 s. Words older than `edge` seconds are shown as settled; the newest
  words are tentative and may still change on the next pass.
* Silero VAD closes a phrase on a pause; the phrase then gets one last full pass and becomes final.
* Phrases longer than `max_phrase` are split at a word boundary, keeping some left context, so each
  pass stays short (fast, low memory) without losing accuracy at the cut.

The recognizer never blocks the audio loop, so the display keeps flowing.
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np

from hushcap.audio import SAMPLE_RATE
from hushcap.text import Word, drop_repeated_word, fix_case, group_words, join

_VAD_WINDOW = 512


@dataclass
class EngineConfig:
    step: float = 0.25  # re-transcribe the open phrase this often while speech goes on (s)
    silence: float = 0.6  # pause that closes a phrase (s)
    edge: float = 0.5  # words this close to the live edge stay tentative (s)
    max_phrase: float = 6.0  # split phrases longer than this (s)
    keep: float = 2.5  # on a split, the last `keep` seconds stay in the open phrase
    context: float = 1.5  # committed audio re-fed as left context after a split (s)
    preroll: float = 0.4  # audio kept before speech so word onsets are not clipped (s)
    min_phrase: float = 0.7  # do not transcribe an open phrase shorter than this (s)


class Caption(NamedTuple):
    """What is on screen *after* the finalized history (finals arrive separately via `on_final`)."""

    live: str  # settled-but-not-final text: phrases awaiting their final pass + the open phrase
    tentative: str  # newest words, may still change


@dataclass
class EngineStats:
    lag: list[float] = field(default_factory=list)  # live edge -> settled text (s)
    pass_seconds: list[float] = field(default_factory=list)
    updates: int = 0

    def summary(self, audio_seconds: float) -> str:
        parts = []
        if self.lag:
            parts.append(f"settle lag avg {np.mean(self.lag):.2f}s p90 {np.percentile(self.lag, 90):.2f}s")
        if self.pass_seconds:
            parts.append(f"decode pass avg {np.mean(self.pass_seconds):.2f}s max {max(self.pass_seconds):.2f}s")
        parts.append(f"display updates {self.updates / max(audio_seconds, 1e-9):.1f}/s")
        return " | ".join(parts)


@dataclass
class _Job:
    final: bool  # True: closed phrase, last pass. False: open phrase, may be revised
    pid: int  # phrase id
    audio: np.ndarray
    t0: float  # absolute time of audio[0]
    now: float  # live edge when submitted
    start: float  # absolute start of the phrase proper (after left context)
    split: bool  # phrase continues a split one (left context present)
    words: list[Word] = field(default_factory=list)
    seconds: float = 0.0
    error: BaseException | None = None


class _Decoder(threading.Thread):
    """Runs recognizer jobs one at a time, off the audio thread."""

    def __init__(self, recognizer):
        super().__init__(daemon=True, name="hushcap-decoder")
        self.recognizer = recognizer
        self.jobs: queue.Queue[_Job | None] = queue.Queue()
        self.results: queue.Queue[_Job] = queue.Queue()

    def run(self) -> None:
        while (job := self.jobs.get()) is not None:
            t = time.perf_counter()
            try:
                stream = self.recognizer.create_stream()
                stream.accept_waveform(SAMPLE_RATE, job.audio)
                self.recognizer.decode_stream(stream)
                job.words = group_words(stream.result.tokens, stream.result.timestamps, job.t0)
            except BaseException as e:  # surfaced on the audio thread
                job.error = e
            job.seconds = time.perf_counter() - t
            self.results.put(job)


class CaptionEngine:
    """Feed it 100 ms chunks with `process()`.

    * `on_final(text, start, end)` is called once per finalized segment (start/end: seconds of audio);
    * `on_update(Caption)` is called whenever the not-yet-final text on screen changes.

    `recognizer` is a sherpa-onnx OfflineRecognizer (or anything with the same create_stream /
    decode_stream interface); `vad` a sherpa-onnx VoiceActivityDetector."""

    def __init__(self, recognizer, vad, config: EngineConfig | None = None,
                 on_update: Callable[[Caption], None] | None = None,
                 on_final: Callable[[str, float, float], None] | None = None):
        self.cfg = config or EngineConfig()
        self.stats = EngineStats()
        self.history: list[str] = []  # finalized segments
        self.now = 0.0  # seconds of audio processed
        self._vad = vad
        self._on_update = on_update
        self._on_final = on_final
        self._decoder = _Decoder(recognizer)
        self._decoder.start()
        self._outstanding = 0  # submitted jobs whose result has not been consumed yet
        empty = np.zeros(0, np.float32)
        self._pending: dict[int, str] = {}  # closed phrases waiting for their final pass
        self._pid = 0
        self._ph, self._ph_t0 = empty, 0.0  # open phrase audio and its absolute start
        self._left = empty  # left context after a split
        self._settled: list[Word] = []  # settled words of the open phrase
        self._tentative: list[Word] = []  # newest words of the open phrase
        self._vbuf = empty
        self._heard_speech = False  # VAD saw speech in the open phrase
        self._last_speech = float("-inf")
        self._last_submit = float("-inf")
        self._shown: Caption | None = None

    # --- public API ------------------------------------------------------------------------------

    @property
    def transcript(self) -> str:
        return " ".join(self.history)

    def process(self, chunk: np.ndarray) -> None:
        chunk = np.asarray(chunk, dtype=np.float32)
        self.now += len(chunk) / SAMPLE_RATE
        self._ph = np.concatenate([self._ph, chunk])
        self._feed_vad(chunk)
        self._collect(block=False)
        if self.now - self._last_speech > self.cfg.silence:
            self._close_phrase()
        elif self._should_decode():
            self._submit(final=False)
        self._emit()

    def flush(self) -> None:
        """End of input: finalize the open phrase and wait for all pending work."""
        self._collect(block=True)
        self._close_phrase()
        self._collect(block=True)
        self._emit()

    def close(self) -> None:
        self._decoder.jobs.put(None)

    # --- internals -------------------------------------------------------------------------------

    def _feed_vad(self, chunk: np.ndarray) -> None:
        self._vbuf = np.concatenate([self._vbuf, chunk])
        while len(self._vbuf) >= _VAD_WINDOW:
            self._vad.accept_waveform(self._vbuf[:_VAD_WINDOW])
            self._vbuf = self._vbuf[_VAD_WINDOW:]
        if self._vad.is_speech_detected():
            self._last_speech = self.now
            self._heard_speech = True
        while not self._vad.empty():  # VAD is only used as a speech/silence flag
            self._vad.pop()

    def _should_decode(self) -> bool:
        return (not self._outstanding
                and self.now - self._ph_t0 > self.cfg.min_phrase
                and self.now - self._last_submit >= self.cfg.step)

    def _submit(self, final: bool) -> None:
        job = _Job(final=final, pid=self._pid, audio=np.concatenate([self._left, self._ph]),
                   t0=self._ph_t0 - len(self._left) / SAMPLE_RATE, now=self.now, start=self._ph_t0,
                   split=len(self._left) > 0)
        self._decoder.jobs.put(job)
        self._outstanding += 1
        self._last_submit = self.now

    def _collect(self, block: bool) -> None:
        while self._outstanding:
            try:
                job = self._decoder.results.get(block=block)
            except queue.Empty:
                return
            self._outstanding -= 1
            if job.error is not None:
                raise RuntimeError("speech recognizer failed") from job.error
            self.stats.pass_seconds.append(job.seconds)
            if job.final:
                self._finish(job)
            else:
                self._apply_pass(job)

    def _last_history(self) -> str:
        return self.history[-1] if self.history else ""

    def _add_history(self, words: list[Word]) -> None:
        text = fix_case(self._last_history(), join(words).strip())
        if text:
            self.history.append(text)
            if self._on_final:
                self._on_final(text, words[0].start, words[-1].end)

    def _apply_pass(self, job: _Job) -> None:
        if job.pid != self._pid:  # that phrase was closed meanwhile
            return
        words = [w for w in job.words if w.start >= self._ph_t0 - 0.04]
        if self._left.size:
            words = drop_repeated_word(words, self._last_history(), self._ph_t0)
        settled = [w for w in words if w.end < job.now - self.cfg.edge]
        self._settled, self._tentative = settled, words[len(settled):]
        self.stats.lag.append(self.now - (settled[-1].end if settled else self._ph_t0))
        if self.now - self._ph_t0 > self.cfg.max_phrase:
            self._split(job.now)

    def _split(self, live_edge: float) -> None:
        """Commit the older part of a long phrase; keep the newest `keep` seconds open."""
        k = 0
        while k < len(self._settled) and self._settled[k].end < live_edge - self.cfg.keep:
            k += 1
        if not k:
            return
        self._add_history(self._settled[:k])
        cut = self._settled[k].start - 0.08 if k < len(self._settled) else self._settled[k - 1].end + 0.2
        n = int(max(0.0, cut - self._ph_t0) * SAMPLE_RATE)
        ctx = int(self.cfg.context * SAMPLE_RATE)
        self._left = np.concatenate([self._left, self._ph[:n]])[-ctx:] if ctx > 0 else self._left[:0]
        self._ph = self._ph[n:]
        self._ph_t0 += n / SAMPLE_RATE
        self._settled = self._settled[k:]

    def _finish(self, job: _Job) -> None:
        words = [w for w in job.words if w.start >= job.start - 0.04]
        if job.split:
            words = drop_repeated_word(words, self._last_history(), job.start)
        self._pending.pop(job.pid, None)
        self._add_history(words)

    def _close_phrase(self) -> None:
        # Also when no pass has run yet (a very short utterance), or it would be lost.
        if self._settled or self._tentative or self._heard_speech:
            self._pending[self._pid] = join(self._settled + self._tentative)
            self._submit(final=True)
            self._pid += 1
            self._settled, self._tentative = [], []
            self._heard_speech = False
        keep = int(self.cfg.preroll * SAMPLE_RATE)
        if len(self._ph) > keep:
            self._ph_t0 += (len(self._ph) - keep) / SAMPLE_RATE
            self._ph = self._ph[-keep:]
        self._left = self._left[:0]

    def _emit(self) -> None:
        previous, parts = self._last_history(), []
        for text in [self._pending[k] for k in sorted(self._pending)] + [join(self._settled)]:
            if text:
                parts.append(fix_case(previous, text))
                previous = parts[-1]
        live = " ".join(parts)
        caption = Caption(live, fix_case(previous, join(self._tentative)))
        if caption != self._shown:
            self._shown = caption
            self.stats.updates += 1
            if self._on_update:
                self._on_update(caption)
