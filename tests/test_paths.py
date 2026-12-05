import sys

import pytest

from hushcap import models, paths
from hushcap import settings as store
from hushcap.settings import Settings, transcript_dir_setting


@pytest.fixture
def frozen_app(monkeypatch, tmp_path):
    """Pretend to be the frozen Windows app at tmp_path/app/hushcap.exe."""
    app = tmp_path / "app"
    app.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app / "hushcap.exe"))
    monkeypatch.setattr(sys, "platform", "win32")
    for var in ("HUSHCAP_CONFIG", "HUSHCAP_MODELS"):
        monkeypatch.delenv(var, raising=False)
    paths.portable_dir.cache_clear()
    yield app
    paths.portable_dir.cache_clear()


def test_not_portable_from_python():
    paths.portable_dir.cache_clear()
    assert paths.app_dir() is None and paths.portable_dir() is None


def test_portable_layout(frozen_app):
    assert paths.portable_dir() == frozen_app
    assert store.settings_path() == frozen_app / "settings.json"
    assert models.models_dir() == frozen_app / "models"
    assert Settings().transcript_path() == frozen_app / "transcripts"
    assert [p.name for p in frozen_app.iterdir()] == []  # the write test leaves nothing behind


def test_environment_overrides_portable(frozen_app, monkeypatch, tmp_path):
    monkeypatch.setenv("HUSHCAP_CONFIG", str(tmp_path / "cfg"))
    monkeypatch.setenv("HUSHCAP_MODELS", str(tmp_path / "m"))
    assert store.settings_path() == tmp_path / "cfg" / "settings.json"
    assert models.models_dir() == tmp_path / "m"


def test_read_only_app_folder_uses_per_user_dirs(frozen_app, monkeypatch):
    monkeypatch.setattr(paths, "_writable", lambda folder: False)
    paths.portable_dir.cache_clear()
    assert paths.portable_dir() is None
    assert store.settings_path().parent != frozen_app


def test_transcript_folder_choices_are_stored_portably(frozen_app, tmp_path):
    assert transcript_dir_setting(str(frozen_app / "transcripts")) == ""  # the default
    assert transcript_dir_setting("") == ""
    inside = transcript_dir_setting(str(frozen_app / "notes" / "meetings"))
    assert inside.replace("\\", "/") == "notes/meetings"
    assert Settings(transcript_dir=inside).transcript_path() == frozen_app / "notes" / "meetings"
    elsewhere = str(tmp_path / "elsewhere")
    assert transcript_dir_setting(elsewhere) == elsewhere
    assert Settings(transcript_dir=elsewhere).transcript_path() == tmp_path / "elsewhere"
