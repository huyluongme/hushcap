from hushcap.ui import Area, parse_monitors


def test_parse_xrandr_monitors():
    out = ("Monitors: 2\n"
           " 0: +*DP-1 2560/597x1440/336+1920+0  DP-1\n"
           " 1: +HDMI-1 1920/527x1080/296+0+0  HDMI-1\n")
    assert parse_monitors(out) == [Area(1920, 0, 2560, 1440, True), Area(0, 0, 1920, 1080, False)]
    assert parse_monitors("") == []
    assert parse_monitors("Monitors: 1\n 0: +XWAYLAND0 1920/510x1080/290+0+-1080  XWAYLAND0\n") == [
        Area(0, -1080, 1920, 1080)]


def test_area_contains():
    a = Area(1920, 0, 2560, 1440)
    assert a.contains(1920, 0) and a.contains(4479, 1439)
    assert not a.contains(1919, 10) and not a.contains(4480, 10)
