import json

from hushcap import settings as store
from hushcap.settings import Settings


def test_missing_or_broken_file_gives_defaults(tmp_path):
    assert store.load(tmp_path / "none.json") == Settings()
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    assert store.load(tmp_path / "bad.json") == Settings()
    (tmp_path / "list.json").write_text("[1, 2]", encoding="utf-8")
    assert store.load(tmp_path / "list.json") == Settings()


def test_roundtrip(tmp_path):
    path = tmp_path / "s.json"
    s = Settings(source="microphone", device="USB Mic", font_size=24, opacity=0.75, theme="light",
                 save_transcripts=True, transcript_dir=str(tmp_path), write_srt=True, geometry="800x120+10+20")
    store.save(s, path)
    assert store.load(path) == s
    assert [p.name for p in tmp_path.iterdir()] == ["s.json"]  # no temp files left behind


def test_invalid_values_fall_back_and_ranges_are_clamped(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({
        "source": "radio", "theme": 3, "font_size": 500, "lines": 0, "opacity": "high",
        "show_tentative": "yes", "threads": True, "unknown_key": 1,
    }), encoding="utf-8")
    s = store.load(path)
    assert s.source == "system" and s.theme == "dark"
    assert s.font_size == 72 and s.lines == 1
    assert s.opacity == Settings().opacity and s.show_tentative is True and s.threads == Settings().threads


def test_update_keeps_other_values(tmp_path):
    path = tmp_path / "s.json"
    store.save(Settings(font_size=30), path)
    store.update(path, geometry="1x1+0+0")
    s = store.load(path)
    assert s.font_size == 30 and s.geometry == "1x1+0+0"


def test_config_dir_override(monkeypatch, tmp_path):
    monkeypatch.setenv("HUSHCAP_CONFIG", str(tmp_path))
    assert store.settings_path() == tmp_path / "settings.json"


def test_default_transcript_dir():
    assert Settings().transcript_path() == store.default_transcript_dir()
    assert Settings(transcript_dir="~/x").transcript_path().name == "x"


def test_xdg_documents_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(store.Path, "home", lambda: tmp_path)
    (tmp_path / "user-dirs.dirs").write_text(
        '# comment\nXDG_DESKTOP_DIR="$HOME/Desktop"\nXDG_DOCUMENTS_DIR="$HOME/Tài liệu"\n', encoding="utf-8")
    assert store._xdg_user_dir("DOCUMENTS") == tmp_path / "Tài liệu"
    assert store._xdg_user_dir("MUSIC") is None
    (tmp_path / "user-dirs.dirs").write_text('XDG_DOCUMENTS_DIR="$HOME/"\n', encoding="utf-8")
    assert store._xdg_user_dir("DOCUMENTS") is None  # pointing at $HOME means the folder is disabled


def test_file_saved_with_a_bom_is_read(tmp_path):
    path = tmp_path / "s.json"
    path.write_text('{"font_size": 30}', encoding="utf-8-sig")
    assert store.load(path).font_size == 30
