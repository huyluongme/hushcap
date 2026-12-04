"""Engine tests with fake models.

Synthetic audio: each "word" is a 0.4 s block of constant amplitude id/1000; silence is 0.
The fake recognizer transcribes every run of constant non-zero samples as the word w<id>,
so the expected transcript is known exactly and stable across re-decodes."""

from types import SimpleNamespace

import numpy as np

from hushcap.audio import CHUNK, SAMPLE_RATE
from hushcap.engine import CaptionEngine, EngineConfig

WORD = int(0.4 * SAMPLE_RATE)


class FakeOfflineRecognizer:
    def create_stream(self):
        stream = SimpleNamespace(audio=None, result=None)
        stream.accept_waveform = lambda sr, a: setattr(stream, "audio", np.asarray(a))
        return stream

    def decode_stream(self, stream):
        a = stream.audio
        tokens, times = [], []
        i = 0
        while i < len(a):
            if a[i] != 0:
                j = i
                while j < len(a) and a[j] == a[i]:
                    j += 1
                tokens.append(f" w{round(float(a[i]) * 1000)}")
                times.append(i / SAMPLE_RATE)
                i = j
            else:
                i += 1
        stream.result = SimpleNamespace(tokens=tokens, timestamps=times)


class FakeVad:
    def __init__(self):
        self._speech = False

    def accept_waveform(self, window):
        self._speech = bool(np.any(window != 0))

    def is_speech_detected(self):
        return self._speech

    def empty(self):
        return True

    def pop(self):
        pass


def speech(first_id: int, n: int) -> np.ndarray:
    return np.concatenate([np.full(WORD, (first_id + k) / 1000, np.float32) for k in range(n)])


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * SAMPLE_RATE), np.float32)


def run_engine(audio: np.ndarray, finals: list | None = None, **cfg):
    updates = []
    on_final = (lambda text, start, end: finals.append((text, start, end))) if finals is not None else None
    engine = CaptionEngine(FakeOfflineRecognizer(), FakeVad(), config=EngineConfig(**cfg),
                           on_update=updates.append, on_final=on_final)
    for i in range(0, len(audio), CHUNK):
        engine.process(audio[i : i + CHUNK])
    engine.flush()
    engine.close()
    return engine, updates


def words(first: int, last: int) -> str:
    return " ".join(f"w{k}" for k in range(first, last + 1))


def test_single_phrase_is_transcribed_exactly():
    engine, updates = run_engine(np.concatenate([silence(0.5), speech(1, 8), silence(1.0)]))
    assert engine.transcript == words(1, 8)
    assert any(u.live for u in updates)  # text was shown before it became final
    assert updates[-1] == ("", "")  # once final, nothing is left in the live part


def test_long_phrase_is_split_without_lost_or_repeated_words():
    # 40 words = 16 s of non-stop speech, far beyond max_phrase -> several splits
    engine, _ = run_engine(np.concatenate([silence(0.5), speech(1, 40), silence(1.0)]), max_phrase=4.0)
    assert engine.transcript == words(1, 40)
    assert len(engine.history) > 1  # it really was split


def test_two_phrases_separated_by_a_pause():
    audio = np.concatenate([silence(0.5), speech(1, 5), silence(1.5), speech(6, 5), silence(1.0)])
    engine, _ = run_engine(audio)
    assert engine.history == [words(1, 5), words(6, 10)]


def test_flush_finalizes_speech_without_trailing_silence():
    engine, _ = run_engine(np.concatenate([silence(0.5), speech(1, 6)]))
    assert engine.transcript == words(1, 6)


def test_very_short_utterance_is_not_lost():
    # 0.25 s "yes" between pauses: ends before any regular pass could run
    blip = np.full(int(0.25 * SAMPLE_RATE), 7 / 1000, np.float32)
    engine, _ = run_engine(np.concatenate([silence(0.3), blip, silence(1.5), speech(1, 3), silence(1.0)]))
    assert engine.history == ["w7", words(1, 3)]


def test_on_final_reports_segments_with_audio_times():
    finals: list = []
    audio = np.concatenate([silence(0.5), speech(1, 30), silence(1.0)])  # 12 s of speech -> splits
    engine, _ = run_engine(audio, finals=finals, max_phrase=4.0)
    assert [t for t, _, _ in finals] == engine.history
    assert " ".join(engine.history) == words(1, 30)
    for (_, start, end), (_, next_start, _) in zip(finals, finals[1:]):
        assert start <= end < next_start
    assert abs(finals[0][1] - 0.5) < 0.05  # first word starts at 0.5 s
    assert abs(finals[-1][2] - (0.5 + 29 * 0.4)) < 0.05  # last word starts at 12.1 s


def test_tentative_words_appear_while_speaking():
    _, updates = run_engine(np.concatenate([silence(0.5), speech(1, 10), silence(1.0)]))
    assert any(u.tentative for u in updates)
