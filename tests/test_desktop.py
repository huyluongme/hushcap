import configparser

from hushcap import desktop


def test_exec_quoting():
    assert desktop._exec_quote("/usr/bin/hushcap") == "/usr/bin/hushcap"
    assert desktop._exec_quote("/opt/my apps/hushcap") == '"/opt/my apps/hushcap"'
    assert desktop._exec_quote('/a"b$c') == '"/a\\"b\\$c"'
    assert desktop._exec_quote("100%") == "100%%"


def test_install_and_remove(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    entry = desktop.install(["/home/u/.local/bin/hushcap"])
    assert entry == tmp_path / "applications" / "hushcap.desktop"
    assert (tmp_path / "icons" / "hicolor" / "256x256" / "apps" / "hushcap.png").stat().st_size > 1000

    parsed = configparser.ConfigParser(interpolation=None)
    parsed.optionxform = str
    parsed.read(entry, encoding="utf-8")
    section = parsed["Desktop Entry"]
    assert section["Exec"] == "/home/u/.local/bin/hushcap"
    assert section["Icon"] == "hushcap" and section["Type"] == "Application"

    assert len(desktop.uninstall()) == 2
    assert not entry.exists()
    assert desktop.uninstall() == []
