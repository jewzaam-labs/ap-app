import pytest

from ap_app import __version__
from ap_app.__main__ import parse_args


def test_defaults_and_flags():
    a = parse_args(["--config", "x.json", "--scale", "1.5", "--debug"])
    assert (a.config, a.scale, a.debug, a.quiet) == ("x.json", 1.5, True, False)


def test_version_flag(capsys: pytest.CaptureFixture[str]):
    with pytest.raises(SystemExit):
        parse_args(["--version"])
    assert __version__ in capsys.readouterr().out
