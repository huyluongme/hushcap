"""Capture session tests with fake models and fake audio sources (see test_engine for the fakes)."""

import queue
import threading
import time

import numpy as np

from hushcap.app import CaptureSession, SessionOptions
from hushcap.audio import CHUNK, AudioSource
from tests.test_engine import FakeOfflineRecognizer, FakeVad, silence, speech


class FakeLiveSource(AudioSource):
    """Endless source: plays `audio` once, then silence. Records open/close."""

    log: list = []

    def __init__(self, kind, device, audio):
        self.kind, self.closed = kind, False
        FakeLiveSource.log.append(("open", kind, device))

        def chunks():
            for i in range(0, len(audio), CHUNK):
                time.sleep(0.002)
                yield audio[i : i + CHUNK]
            while True:
                time.sleep(0.002)
                yield np.zeros(CHUNK, np.float32)

        super().__init__(f"fake {kind}", chunks())

    def close(self):
        FakeLiveSource.log.append(("close", self.kind))
        super().close()


def make_session(audio, **options):
    messages: queue.Queue = queue.Queue()
    FakeLiveSource.log = []
    session = CaptureSession(
        SessionOptions(**options), messages,
        prepare=lambda s: (FakeOfflineRecognizer(), FakeVad()),
        open_source=lambda kind, device: FakeLiveSource(kind, device, audio),
        open_file=lambda path: AudioSource("file", iter([audio[i : i + CHUNK] for i in range(0, len(audio), CHUNK)])),
    )
    return session, messages


def drain(messages, until=None, timeout=10.0):
    got, deadline = [], time.time() + timeout
    while time.time() < deadline:
        try:
            item = messages.get(timeout=0.05)
        except queue.Empty:
            continue
        got.append(item)
        if until and until(item, got):
            break
    return got


def finals(items):
    return [v.text for k, v in items if k == "final"]


def test_file_replay_runs_to_the_end(tmp_path):
    audio = np.concatenate([silence(0.5), speech(1, 5), silence(1.0)])
    session, messages = make_session(audio, file=tmp_path / "x.wav", save_on_exit=tmp_path / "out.txt")
    session.start()
    items = drain(messages, until=lambda item, _: item[0] == "done")
    session.join(5)
    assert finals(items) == ["w1 w2 w3 w4 w5"]
    assert (tmp_path / "out.txt").read_text(encoding="utf-8").endswith("w1 w2 w3 w4 w5\n")


def test_pause_releases_the_device_and_resume_reopens_it():
    audio = np.concatenate([silence(0.3), speech(1, 3), silence(1.0)])
    session, messages = make_session(audio)
    session.start()
    drain(messages, until=lambda item, got: finals(got))  # first phrase finalized
    session.send("pause")
    drain(messages, until=lambda item, _: item[0] == "state" and item[1].paused)
    assert FakeLiveSource.log[-1] == ("close", "system")
    session.send("resume")
    drain(messages, until=lambda item, _: item[0] == "state" and item[1].listening)
    assert FakeLiveSource.log[-1] == ("open", "system", "")
    session.stop()
    session.join(5)
    assert not session.is_alive()


def test_switching_source_reopens_with_the_new_device():
    session, messages = make_session(silence(0.5))
    session.start()
    drain(messages, until=lambda item, _: item[0] == "state" and item[1].listening)
    session.send("source", "microphone", "USB Mic")
    drain(messages, until=lambda item, _: item[0] == "state" and item[1].source == "fake microphone")
    assert ("open", "microphone", "USB Mic") in FakeLiveSource.log
    assert ("close", "system") in FakeLiveSource.log
    session.stop()
    session.join(5)


def test_transcripts_can_be_enabled_while_running(tmp_path):
    audio = np.concatenate([silence(0.3), speech(1, 3), silence(1.2), speech(4, 3), silence(1.0)])
    session, messages = make_session(audio)
    session.send("transcripts", True, tmp_path, False)  # queued before the first phrase is final
    session.start()
    items = drain(messages, until=lambda item, got: len(finals(got)) == 2)
    session.stop()
    session.join(5)
    files = list(tmp_path.glob("hushcap-*.txt"))
    assert len(files) == 1
    assert [line.split("] ", 1)[1] for line in files[0].read_text(encoding="utf-8").splitlines()] == finals(items)
    assert any(k == "state" and v.recording for k, v in items)


def test_declining_the_download_ends_quietly():
    messages: queue.Queue = queue.Queue()
    session = CaptureSession(SessionOptions(), messages, prepare=lambda s: None,
                             open_source=lambda *a: None, open_file=lambda *a: None)
    session.start()
    session.join(5)
    assert drain(messages, until=lambda item, _: item[0] == "done", timeout=2)[-1] == ("done", None)


def test_stop_while_paused_does_not_hang():
    session, messages = make_session(silence(0.5))
    session.start()
    drain(messages, until=lambda item, _: item[0] == "state" and item[1].listening)
    session.send("pause")
    drain(messages, until=lambda item, _: item[0] == "state" and item[1].paused)
    stopper = threading.Timer(0.1, session.stop)
    stopper.start()
    session.join(5)
    assert not session.is_alive()
