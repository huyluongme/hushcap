from datetime import datetime

from hushcap.transcript import Segment, TranscriptWriter, srt_time, write_segments

T0 = datetime(2026, 12, 4, 14, 30, 5)


def test_srt_time():
    assert srt_time(0) == "00:00:00,000"
    assert srt_time(3661.5) == "01:01:01,500"
    assert srt_time(-1) == "00:00:00,000"


def test_writer_creates_file_on_first_segment_and_appends(tmp_path):
    w = TranscriptWriter(tmp_path / "out", srt=True, clock=lambda: T0)
    assert w.path is None and not (tmp_path / "out").exists()
    w.add(Segment("Hello there.", 1.0, 1.6, T0))
    w.add(Segment("General Kenobi.", 2.0, 2.5, T0))
    assert w.path == tmp_path / "out" / "hushcap-2026-12-04_14-30-05.txt"
    assert w.path.read_text(encoding="utf-8") == "[14:30:05] Hello there.\n[14:30:05] General Kenobi.\n"
    srt = w.path.with_suffix(".srt").read_text(encoding="utf-8")
    assert srt.startswith("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n\n2\n00:00:02,000 --> ")


def test_write_segments_by_extension(tmp_path):
    segments = [Segment("One.", 0.5, 0.9, T0), Segment("Two.", 1.5, 3.0, T0)]
    txt = write_segments(tmp_path / "t.txt", segments).read_text(encoding="utf-8")
    assert txt == "[14:30:05] One.\n[14:30:05] Two.\n"
    srt = write_segments(tmp_path / "t.srt", segments).read_text(encoding="utf-8")
    assert "2\n00:00:01,500 --> 00:00:03,300\nTwo.\n" in srt
