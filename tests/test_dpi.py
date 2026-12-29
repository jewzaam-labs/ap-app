"""Display scale override validation."""

from unittest import mock

import pytest

from ap_app import dpi


@pytest.fixture(autouse=True)
def detected_100_percent(monkeypatch):
    monkeypatch.setattr(dpi, "detect_scale_factor", lambda root: 1.0)


def fake_root() -> mock.MagicMock:
    return mock.MagicMock()


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1.0, 0.0, 0.1, 100.0])
def test_unusable_override_falls_back_to_detection(bad, caplog):
    root = fake_root()
    assert dpi.apply_dpi_scaling(root, override=bad) == 1.0
    assert "ignoring the display scale" in caplog.text


@pytest.mark.parametrize("env", ["nan", "inf", "99", "abc"])
def test_unusable_env_override_falls_back(env, monkeypatch):
    monkeypatch.setenv(dpi.ENV_VAR, env)
    assert dpi.apply_dpi_scaling(fake_root()) == 1.0


def test_sane_override_is_used():
    assert dpi.apply_dpi_scaling(fake_root(), override=1.5) == 1.5


def test_failed_dpi_awareness_call_is_logged(monkeypatch, caplog):
    import sys
    import types

    shcore = types.SimpleNamespace(SetProcessDpiAwareness=lambda level: 0x80070057)
    fake_ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(shcore=shcore))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)
    dpi.set_process_dpi_aware()
    assert "HRESULT 0x80070057" in caplog.text
