import platform
import sys

from hushcap import cli


def test_tune_malloc_only_on_glibc_linux():
    expected = sys.platform.startswith("linux") and platform.libc_ver()[0] == "glibc"
    assert cli.tune_malloc() == expected


def test_cli_overrides_are_not_saved(monkeypatch, tmp_path):
    monkeypatch.setenv("HUSHCAP_CONFIG", str(tmp_path))
    args = cli.build_parser().parse_args(["run", "--mic", "--font-size", "30"])
    s = cli.effective_settings(args)
    assert s.source == "microphone" and s.font_size == 30
    assert not (tmp_path / "settings.json").exists()


def test_desktop_command_is_linux_only(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    code = cli.main(["desktop"])
    if sys.platform.startswith("linux"):
        assert code == 0 and (tmp_path / "applications" / "hushcap.desktop").exists()
        assert cli.main(["desktop", "--remove"]) == 0
        assert not (tmp_path / "applications" / "hushcap.desktop").exists()
    else:
        assert code == 2
