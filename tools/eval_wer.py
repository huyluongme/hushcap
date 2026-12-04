"""Reproducible accuracy check on Indian-accented English (EDACC test set, University of Edinburgh).

Downloads the Indian-English utterances of EDACC via the Hugging Face datasets-server API, joins them
into one recording, replays it through hushcap in real time and reports word error rate (WER).

    python tools/eval_wer.py                       # fetch data (once) and evaluate
    python tools/eval_wer.py --wav x.wav --ref x.txt   # evaluate your own recording + reference text

The audio is only downloaded for evaluation; it is not part of this repository.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://datasets-server.huggingface.co/filter?dataset=edinburghcstr/edacc&config=default&split=test&"
WHERE = "\"accent\" ILIKE '%india%' OR \"raw_accent\" ILIKE '%india%' OR \"l1\" ILIKE '%hindi%'"
FILLERS = {"um", "uh", "hmm", "mm", "erm", "ah"}
DIGITS = dict(zip("0123456789", ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]))


def normalize(text: str) -> list[str]:
    text = re.sub(r"^\[\d\d:\d\d:\d\d\] ", "", text, flags=re.M)  # transcript timestamps
    text = re.sub(r"<[^>]+>", " ", text).lower().replace("-", " ")
    words = [DIGITS.get(w, w) for w in re.sub(r"[^a-z0-9' ]", " ", text).split()]
    return [w for w in words if w not in FILLERS]


def edit_distance(ref: list[str], hyp: list[str]) -> int:
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1]


def fetch_edacc(out: Path, max_seconds: float = 30.0, per_speaker: int = 12) -> tuple[Path, Path]:
    """The benchmark set: the first `per_speaker` usable utterances (>= 7 words) of each speaker,
    minus clips longer than `max_seconds` (a few EDACC segments are mis-aligned). 27 clips, 569 words."""
    import numpy as np

    from hushcap.audio import SAMPLE_RATE, read_wav, resample, write_wav

    wav, ref = out / "edacc-indian.wav", out / "edacc-indian.txt"
    if wav.exists() and ref.exists():
        return wav, ref
    out.mkdir(parents=True, exist_ok=True)
    rows, offset = [], 0
    while True:
        query = urllib.parse.urlencode({"where": WHERE, "offset": offset, "length": 100})
        page = json.load(urllib.request.urlopen(API + query, timeout=60))
        rows += [r["row"] for r in page["rows"]]
        offset += 100
        if offset >= page["num_rows_total"]:
            break
    pieces, texts, rate, taken = [], [], SAMPLE_RATE, {}
    for row in rows:
        words = re.sub(r"<[^>]+>", " ", row["text"]).split()
        if "IGNORE_TIME_SEGMENT_IN_SCORING" in row["text"] or len(words) < 7:
            continue
        if taken.get(row["speaker"], 0) >= per_speaker:
            continue
        taken[row["speaker"]] = taken.get(row["speaker"], 0) + 1
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(urllib.request.urlopen(row["audio"][0]["src"], timeout=60).read())
        audio, sr = read_wav(tmp.name)
        Path(tmp.name).unlink()
        if len(audio) / sr > max_seconds:  # a few EDACC segments are mis-aligned (minutes long)
            continue
        audio = resample(audio, sr, rate)
        pieces += [audio, np.zeros(int(rate * 0.75), np.float32)]
        texts.append(row["text"])
    write_wav(wav, np.concatenate(pieces), rate)
    ref.write_text(" ".join(texts), encoding="utf-8")
    print(f"prepared {len(texts)} utterances, {sum(len(p) for p in pieces) / rate:.0f} s of audio")
    return wav, ref


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wav", type=Path)
    ap.add_argument("--ref", type=Path)
    ap.add_argument("--data", type=Path, default=Path("eval-data"))
    args = ap.parse_args()

    wav, ref = (args.wav, args.ref) if args.wav else fetch_edacc(args.data)
    hyp_file = args.data / "hypothesis.txt"
    args.data.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "hushcap", "run", "--file", str(wav), "--console", "--save", str(hyp_file), "--debug"]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    stats = [line for line in proc.stderr.splitlines()
             if line.startswith("[hushcap]") and ("|" in line or "memory" in line)]
    if proc.returncode != 0 or not hyp_file.exists():
        print(proc.stderr, file=sys.stderr)
        return 1
    r, h = normalize(ref.read_text(encoding="utf-8")), normalize(hyp_file.read_text(encoding="utf-8"))
    errors = edit_distance(r, h)
    print(f"WER {100 * errors / len(r):.1f}% ({errors}/{len(r)} words)")
    for line in stats:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
