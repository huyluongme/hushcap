"""Model registry, verified downloads and loading."""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from hushcap import __version__
from hushcap.audio import SAMPLE_RATE
from hushcap.paths import portable_dir

RELEASE_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"


@dataclass(frozen=True)
class ModelSpec:
    key: str
    title: str
    archive: str  # release asset name
    sha256: str
    size_mb: int
    license: str
    dirname: str | None = None  # extracted directory (None: single-file asset)
    files: dict[str, str] = field(default_factory=dict)  # role -> filename inside dirname
    model_type: str = ""

    def path(self, root: Path, role: str | None = None) -> Path:
        if self.dirname is None:
            return root / self.archive
        return root / self.dirname / self.files[role] if role else root / self.dirname

    def is_installed(self, root: Path) -> bool:
        if self.dirname is None:
            return self.path(root).is_file()
        return all(self.path(root, role).is_file() for role in self.files)


# Only models under well-known open licenses are listed here. Before adding one, check the license of
# the exact upstream checkpoint it was converted from (not just the converter's repository).
MODELS: dict[str, ModelSpec] = {
    "parakeet-110m": ModelSpec(
        key="parakeet-110m",
        title="NVIDIA Parakeet-TDT 110M (int8), English, punctuation + casing",
        archive="sherpa-onnx-nemo-parakeet_tdt_transducer_110m-en-36000-int8.tar.bz2",
        sha256="f628312e9fdf8686374cb01a69425c41732529d540860311f16f37cbc32cfe9b",
        size_mb=108,
        license="CC-BY-4.0, converted from https://huggingface.co/nvidia/parakeet-tdt_ctc-110m",
        dirname="sherpa-onnx-nemo-parakeet_tdt_transducer_110m-en-36000-int8",
        files={"encoder": "encoder.int8.onnx", "decoder": "decoder.int8.onnx",
               "joiner": "joiner.int8.onnx", "tokens": "tokens.txt"},
        model_type="nemo_transducer",
    ),
    "silero-vad": ModelSpec(
        key="silero-vad",
        title="Silero VAD (voice activity detection)",
        archive="silero_vad.onnx",
        sha256="9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
        size_mb=1,
        license="MIT, https://github.com/snakers4/silero-vad",
    ),
}

RECOGNIZER = "parakeet-110m"
REQUIRED = ["silero-vad", RECOGNIZER]


class IntegrityError(RuntimeError):
    pass


def models_dir() -> Path:
    """Where models live: $HUSHCAP_MODELS, else `models` in the app folder (portable Windows app),
    else the platform's per-user data directory."""
    env = os.environ.get("HUSHCAP_MODELS")
    if env:
        return Path(env).expanduser()
    portable = portable_dir()
    if portable:
        return portable / "models"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "hushcap" / "models"


def missing_models(root: Path) -> list[ModelSpec]:
    return [MODELS[m] for m in REQUIRED if not MODELS[m].is_installed(root)]


def safe_extract(archive: Path, dest: Path) -> None:
    """Extract a .tar.bz2 refusing links and anything that would land outside `dest`.
    Test audio bundled with upstream archives is skipped."""
    dest = dest.resolve()
    with tarfile.open(archive, "r:bz2") as tar:
        members = []
        for m in tar.getmembers():
            target = (dest / m.name).resolve()
            if target != dest and dest not in target.parents:
                raise IntegrityError(f"unsafe path in archive: {m.name}")
            if not (m.isfile() or m.isdir()):
                raise IntegrityError(f"unsupported member type in archive: {m.name}")
            if "/test_wavs" in m.name:
                continue
            members.append(m)
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, members=members, filter="data")
        else:  # Python < 3.10.12 / 3.11.4: members were validated above
            tar.extractall(dest, members=members)  # noqa: S202


def download(spec: ModelSpec, root: Path, progress: Callable[[str], None] = print) -> None:
    """Download a model, verify its SHA-256, then install it under `root`.

    Installation is atomic: files are unpacked into a temporary directory and moved into place
    only when complete, so an interrupted run never leaves a half-installed model behind."""
    root.mkdir(parents=True, exist_ok=True)
    for stale in root.glob("*.part"):  # left over by an interrupted run
        stale.unlink(missing_ok=True)
    url = f"{RELEASE_URL}/{spec.archive}"
    request = urllib.request.Request(url, headers={"User-Agent": f"hushcap/{__version__}"})
    digest = hashlib.sha256()
    fd, tmp_name = tempfile.mkstemp(dir=root, suffix=".part")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out, urllib.request.urlopen(request, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done, shown = 0, -1
            while chunk := resp.read(1 << 20):
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                pct = done * 100 // total if total else -1
                if pct >= 0 and pct // 10 != shown:
                    shown = pct // 10
                    progress(f"downloading {spec.key}: {done / 1e6:.0f} / {total / 1e6:.0f} MB")
        progress(f"verifying {spec.key}...")
        if digest.hexdigest() != spec.sha256:
            raise IntegrityError(f"{spec.archive}: SHA-256 mismatch - download corrupted or tampered with")
        if spec.dirname is None:
            os.replace(tmp, spec.path(root))
            return
        progress(f"unpacking {spec.key}...")
        staging = Path(tempfile.mkdtemp(dir=root, prefix=".unpack-"))
        try:
            safe_extract(tmp, staging)
            final = spec.path(root)
            if final.exists():  # e.g. an incomplete install from an older version
                shutil.rmtree(final)
            os.replace(staging / spec.dirname, final)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    finally:
        tmp.unlink(missing_ok=True)


# --- loading -------------------------------------------------------------------------------------

def load_offline(spec: ModelSpec, root: Path, threads: int):
    import sherpa_onnx

    p = lambda role: str(spec.path(root, role))  # noqa: E731
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        tokens=p("tokens"), encoder=p("encoder"), decoder=p("decoder"), joiner=p("joiner"),
        num_threads=threads, model_type=spec.model_type)


def load_vad(root: Path):
    import sherpa_onnx

    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = str(MODELS["silero-vad"].path(root))
    cfg.silero_vad.threshold = 0.5
    cfg.silero_vad.min_silence_duration = 0.25
    cfg.silero_vad.min_speech_duration = 0.1
    cfg.sample_rate = SAMPLE_RATE
    return sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=60)
