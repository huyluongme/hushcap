from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path

import pytest

from hushcap import models
from hushcap.models import MODELS, REQUIRED, IntegrityError, ModelSpec, missing_models, models_dir, safe_extract


def _make_tar(path: Path, entries: dict) -> None:
    with tarfile.open(path, "w:bz2") as tar:
        for name, data in entries.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_models_dir_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("HUSHCAP_MODELS", str(tmp_path))
    assert models_dir() == tmp_path


def test_required_models_are_registered_with_open_licenses():
    for key in REQUIRED:
        assert key in MODELS
        assert MODELS[key].license.split(",")[0] in {"MIT", "CC-BY-4.0", "Apache-2.0"}


def test_missing_models(tmp_path):
    assert {m.key for m in missing_models(tmp_path)} == {"silero-vad", "parakeet-110m"}


def test_safe_extract_skips_test_audio(tmp_path):
    archive = tmp_path / "m.tar.bz2"
    _make_tar(archive, {"model/tokens.txt": b"a 0", "model/test_wavs/0.wav": b"RIFF"})
    safe_extract(archive, tmp_path / "out")
    assert (tmp_path / "out/model/tokens.txt").read_bytes() == b"a 0"
    assert not (tmp_path / "out/model/test_wavs").exists()


def test_safe_extract_rejects_path_traversal(tmp_path):
    archive = tmp_path / "evil.tar.bz2"
    _make_tar(archive, {"../evil.txt": b"x"})
    with pytest.raises(IntegrityError):
        safe_extract(archive, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


class _FakeResponse(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _spec(payload: bytes, sha: str | None = None) -> ModelSpec:
    return ModelSpec(key="t", title="t", archive="t.onnx", size_mb=0, license="MIT",
                     sha256=sha or hashlib.sha256(payload).hexdigest())


def test_download_verifies_checksum(monkeypatch, tmp_path):
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **k: _FakeResponse(b"weights"))
    models.download(_spec(b"weights"), tmp_path, progress=lambda _: None)
    assert (tmp_path / "t.onnx").read_bytes() == b"weights"


def test_download_rejects_tampered_file(monkeypatch, tmp_path):
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **k: _FakeResponse(b"evil"))
    with pytest.raises(IntegrityError):
        models.download(_spec(b"weights"), tmp_path, progress=lambda _: None)
    assert list(tmp_path.iterdir()) == []  # nothing installed, temp file removed


def test_download_installs_archive_atomically_and_cleans_up(monkeypatch, tmp_path):
    archive = tmp_path / "src.tar.bz2"
    _make_tar(archive, {"m/tokens.txt": b"a 0", "m/test_wavs/0.wav": b"RIFF"})
    payload = archive.read_bytes()
    root = tmp_path / "models"
    root.mkdir()
    (root / "old.part").write_bytes(b"stale")  # left by an interrupted run
    (root / "m").mkdir()  # half-installed model from an interrupted older version
    spec = ModelSpec(key="m", title="m", archive="m.tar.bz2", size_mb=0, license="MIT", dirname="m",
                     files={"tokens": "tokens.txt"}, sha256=hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **k: _FakeResponse(payload))
    models.download(spec, root, progress=lambda _: None)
    assert spec.is_installed(root)
    assert sorted(p.name for p in root.iterdir()) == ["m"]  # no .part, no staging dir
    assert not (root / "m" / "test_wavs").exists()
