import json
from pathlib import Path

import pytest

from ap_app import config
from ap_app.settings import RigSettings, Settings, load_settings, save_settings


def test_missing_file_gives_defaults_without_warning(tmp_path: Path):
    assert load_settings(tmp_path / "none.json") == (Settings(), [])


def test_round_trip(tmp_path: Path):
    path = tmp_path / "sub" / "settings.json"
    s = Settings(data_root="/data", done=["2a"], keys_light=["GAIN"])
    s.rigs["C9E@f10.0+X"] = RigSettings(enabled=True, max_rms=0.8, max_hfr=None)
    save_settings(s, path)
    loaded, warnings = load_settings(path)
    assert warnings == [] and loaded == s


def test_defaults_mirror_the_scripts():
    s = Settings()
    assert s.keys_light == ["INSTRUME", "OFFSET", "READOUTM", "GAIN", "OBJECT"]
    assert s.keys_flat[-1] == "FILTER" and "FILTER" not in s.keys_bias_dark
    assert s.keys_remove == ["OBJECT", "RA", "OBJCTRA", "DEC", "OBJCTDEC"]
    assert s.reject_dir.endswith(r"_Rejects\00_Reject_ap-cull-light")


def test_corrupt_file_is_backed_up_and_reported(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    s, warnings = load_settings(path)
    assert s == Settings() and "settings.json.bad-" in warnings[0]
    assert len(list(tmp_path.glob("settings.json.bad-*"))) == 1
    assert path.read_text(encoding="utf-8") == "{not json"  # the original stays


def test_wrong_top_level_type(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text("[1, 2]", encoding="utf-8")
    assert "top level" in load_settings(path)[1][0]


def test_newer_version_is_refused_not_loaded(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"version": config.SETTINGS_VERSION + 1, "data_root": "/x"}),
        encoding="utf-8",
    )
    s, warnings = load_settings(path)
    assert s.data_root == Settings().data_root and "newer version" in warnings[0]
    assert list(tmp_path.glob("settings.json.bad-*"))


def test_dropped_entries_are_kept_readable_backed_up_and_listed(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "data_root": "/ok",
                "raw_light": 5,  # wrong type
                "mystery": True,  # unknown key
                "discover_max_separation": True,  # bool is not a number
                "rigs": {
                    "A@f1.0+B": {"enabled": True, "max_rms": "x", "zzz": 1},
                    "C@f1.0+D": "not an object",
                },
            }
        ),
        encoding="utf-8",
    )
    s, warnings = load_settings(path)
    text = "\n".join(warnings)
    assert s.data_root == "/ok" and s.raw_light == Settings().raw_light
    assert s.rigs["A@f1.0+B"].enabled and s.rigs["A@f1.0+B"].max_rms == 2.0
    assert "unknown key 'mystery'" in text and "raw_light" in text
    assert "bad value for max_rms" in text and "unknown key 'zzz'" in text
    assert "discover_max_separation" in text and "'C@f1.0+D'" in text
    assert list(tmp_path.glob("settings.json.bad-*"))


def test_rigs_not_an_object(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"rigs": []}), encoding="utf-8")
    assert "'rigs' is not an object" in "\n".join(load_settings(path)[1])


def test_failed_write_keeps_old_file_and_removes_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    path = tmp_path / "settings.json"
    save_settings(Settings(data_root="/old"), path)

    def boom(self: Path, target: Path) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", boom)
    with pytest.raises(OSError):
        save_settings(Settings(data_root="/new"), path)
    monkeypatch.undo()
    assert load_settings(path)[0].data_root == "/old"
    assert not list(tmp_path.glob("*.tmp"))


def test_enabled_rigs_sorted():
    s = Settings(rigs={"b": RigSettings(enabled=True), "a": RigSettings(enabled=True)})
    s.rigs["c"] = RigSettings()
    assert s.enabled_rigs() == ["a", "b"]


def test_config_base_falls_back_to_dot_config(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("APPDATA", raising=False)
    assert config.config_base().replace("\\", "/").endswith("/.config")
    monkeypatch.setenv("APPDATA", "/ad")
    assert config.config_base() == "/ad"


def test_non_finite_numbers_in_the_file_are_dropped(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text(
        '{"discover_max_separation": NaN,'
        ' "rigs": {"C9E@f10.0+X": {"max_rms": Infinity}}}',
        encoding="utf-8",
    )
    loaded, warnings = load_settings(path)
    assert loaded.discover_max_separation == config.DEFAULT_DISCOVER_MAX_SEPARATION
    assert loaded.rigs["C9E@f10.0+X"].max_rms == config.DEFAULT_MAX_RMS
    assert warnings


def test_rig_names_that_are_not_one_path_component_are_dropped(tmp_path: Path):
    good = "C9E@f10.0+ZWO ASI2600MM Pro"
    names = [good, "../x@f1.0+a", "a@f1.0+../../b", "a@f1.0+b/c", "plain"]
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"rigs": {n: {"enabled": True} for n in names}}), encoding="utf-8"
    )
    loaded, warnings = load_settings(path)
    assert list(loaded.rigs) == [good]
    assert sum("not a valid rig folder name" in w for w in warnings) == 4


def test_every_dropped_item_is_logged(tmp_path: Path, caplog):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"bogus": 1, "geometry": 5}), encoding="utf-8")
    with caplog.at_level("WARNING", logger="ap_app.settings"):
        load_settings(path)
    assert "unknown key 'bogus'" in caplog.text
    assert "bad value for 'geometry'" in caplog.text
    caplog.clear()
    path.write_text("{not json", encoding="utf-8")
    with caplog.at_level("WARNING", logger="ap_app.settings"):
        load_settings(path)
    assert "Defaults loaded" in caplog.text


def test_settings_path_fields_match_default_paths():
    assert {k for k in config.DEFAULT_PATHS} <= set(Settings.__dataclass_fields__)
    assert Settings().raw_light == config.DEFAULT_PATHS["raw_light"]
    for key, value in config.DEFAULT_PATHS.items():
        assert getattr(Settings(), key) == value
