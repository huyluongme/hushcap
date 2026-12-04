"""Audio sources. Every source yields float32 mono 16 kHz chunks of 100 ms."""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
CHUNK = SAMPLE_RATE // 10  # 100 ms


class AudioSource:
    """An iterable of audio chunks with a human-readable name."""

    def __init__(self, name: str, chunks: Iterator[np.ndarray]):
        self.name = name
        self._chunks = chunks

    def __iter__(self) -> Iterator[np.ndarray]:
        return self._chunks


def _record(device) -> Iterator[np.ndarray]:
    with device.recorder(samplerate=SAMPLE_RATE, channels=1, blocksize=CHUNK) as rec:
        while True:
            yield rec.record(numframes=CHUNK)[:, 0].astype(np.float32)


def system_audio() -> AudioSource:
    """What the computer is playing: WASAPI loopback on Windows,
    the default sink's monitor source on Linux (PulseAudio / PipeWire)."""
    import soundcard as sc

    speaker = sc.default_speaker()
    device = sc.get_microphone(id=str(speaker.name), include_loopback=True)
    return AudioSource(f"system audio ({speaker.name})", _record(device))


def microphone() -> AudioSource:
    import soundcard as sc

    device = sc.default_microphone()
    return AudioSource(f"microphone ({device.name})", _record(device))


def resample(audio: np.ndarray, sr: int, target: int = SAMPLE_RATE) -> np.ndarray:
    if sr == target:
        return audio.astype(np.float32)
    positions = np.arange(0, len(audio), sr / target)
    return np.interp(positions, np.arange(len(audio)), audio).astype(np.float32)


def file_replay(path: str | Path, realtime: bool = True, tail_silence: float = 2.0) -> AudioSource:
    """Replay an audio file as if it were live (for testing and evaluation; nothing is played)."""
    import soundfile as sf

    audio, sr = sf.read(str(path), dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    audio = np.concatenate([resample(audio, sr), np.zeros(int(SAMPLE_RATE * tail_silence), np.float32)])

    def chunks() -> Iterator[np.ndarray]:
        t0 = time.perf_counter()
        for k, i in enumerate(range(0, len(audio), CHUNK)):
            if realtime:  # wall-clock pacing, like a recorder that keeps buffering while we decode
                delay = t0 + (k + 1) * CHUNK / SAMPLE_RATE - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
            yield audio[i : i + CHUNK]

    return AudioSource(f"file {Path(path).name}", chunks())
