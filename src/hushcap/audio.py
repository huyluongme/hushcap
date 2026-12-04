"""Audio sources. Every source yields float32 mono 16 kHz chunks of 100 ms."""

from __future__ import annotations

import time
import wave
from collections.abc import Iterator
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
CHUNK = SAMPLE_RATE // 10  # 100 ms


class AudioSource:
    """An iterable of audio chunks with a human-readable name. `close()` releases the device."""

    def __init__(self, name: str, chunks: Iterator[np.ndarray]):
        self.name = name
        self._chunks = chunks

    def __iter__(self) -> Iterator[np.ndarray]:
        return self._chunks

    def close(self) -> None:
        close = getattr(self._chunks, "close", None)
        if close:
            close()  # runs the generator's `with recorder` exit, releasing the device


def _record(device) -> Iterator[np.ndarray]:
    with device.recorder(samplerate=SAMPLE_RATE, channels=1, blocksize=CHUNK) as rec:
        while True:
            yield rec.record(numframes=CHUNK)[:, 0].astype(np.float32)


def _by_name(devices, name: str):
    return next((d for d in devices if d.name == name), None) if name else None


def list_devices(kind: str) -> list[str]:
    """Names of output devices (kind "system": their audio can be captured) or microphones."""
    import soundcard as sc

    devices = sc.all_speakers() if kind == "system" else sc.all_microphones()
    return [d.name for d in devices]


def system_audio(device: str = "") -> AudioSource:
    """What the computer plays on `device` (default output if empty or not found): WASAPI loopback
    on Windows, the sink's monitor source on Linux (PulseAudio / PipeWire)."""
    import soundcard as sc

    speaker = _by_name(sc.all_speakers(), device) or sc.default_speaker()
    loopback = sc.get_microphone(id=str(speaker.name), include_loopback=True)
    return AudioSource(f"system audio ({speaker.name})", _record(loopback))


def microphone(device: str = "") -> AudioSource:
    import soundcard as sc

    mic = _by_name(sc.all_microphones(), device) or sc.default_microphone()
    return AudioSource(f"microphone ({mic.name})", _record(mic))


def open_source(kind: str, device: str = "") -> AudioSource:
    return microphone(device) if kind == "microphone" else system_audio(device)


def resample(audio: np.ndarray, sr: int, target: int = SAMPLE_RATE) -> np.ndarray:
    if sr == target:
        return audio.astype(np.float32)
    positions = np.arange(0, len(audio), sr / target)
    return np.interp(positions, np.arange(len(audio)), audio).astype(np.float32)


_PCM_DTYPES = {1: np.uint8, 2: np.int16, 4: np.int32}


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    """Read a PCM WAV file (8/16/32-bit, any channel count) as mono float32 in [-1, 1]."""
    with wave.open(str(path), "rb") as w:
        width, channels, rate = w.getsampwidth(), w.getnchannels(), w.getframerate()
        if width not in _PCM_DTYPES:
            raise ValueError(f"{path}: unsupported WAV sample width ({width * 8}-bit); use 8/16/32-bit PCM")
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=_PCM_DTYPES[width]).astype(np.float32)
    if width == 1:  # 8-bit WAV is unsigned
        data -= 128.0
    data /= float(2 ** (8 * width - 1))
    return data.reshape(-1, channels).mean(axis=1), rate


def write_wav(path: str | Path, audio: np.ndarray, rate: int) -> None:
    """Write mono float32 audio as 16-bit PCM WAV."""
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def file_replay(path: str | Path, realtime: bool = True, tail_silence: float = 2.0) -> AudioSource:
    """Replay a WAV file as if it were live (for testing and evaluation; nothing is played)."""
    audio, sr = read_wav(path)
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
