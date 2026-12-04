import wave

import numpy as np
import pytest

from hushcap.audio import CHUNK, SAMPLE_RATE, file_replay, read_wav, resample, write_wav


def test_wav_roundtrip(tmp_path):
    t = np.arange(16_000) / 16_000
    tone = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    write_wav(tmp_path / "a.wav", tone, 16_000)
    audio, rate = read_wav(tmp_path / "a.wav")
    assert rate == 16_000
    assert np.max(np.abs(audio - tone)) < 1e-3


def test_read_wav_downmixes_stereo(tmp_path):
    pcm = np.array([[1000, 3000], [-2000, 0]], dtype="<i2")
    with wave.open(str(tmp_path / "s.wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(pcm.tobytes())
    audio, rate = read_wav(tmp_path / "s.wav")
    assert rate == 8000
    assert np.allclose(audio, [2000 / 32768, -1000 / 32768])


def test_read_wav_rejects_24_bit(tmp_path):
    with wave.open(str(tmp_path / "x.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(3)
        w.setframerate(8000)
        w.writeframes(b"\x00" * 9)
    with pytest.raises(ValueError):
        read_wav(tmp_path / "x.wav")


def test_resample_length():
    assert len(resample(np.zeros(32_000, np.float32), 32_000)) == SAMPLE_RATE


def test_file_replay_chunks(tmp_path):
    write_wav(tmp_path / "a.wav", np.zeros(SAMPLE_RATE, np.float32), SAMPLE_RATE)
    chunks = list(file_replay(tmp_path / "a.wav", realtime=False, tail_silence=0.0))
    assert len(chunks) == 10 and all(len(c) == CHUNK for c in chunks)
