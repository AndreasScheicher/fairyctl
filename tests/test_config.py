import pytest

from fairyctl import config


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.delenv(config.CONFIG_ENV, raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)


def test_default_path_is_under_home(monkeypatch, tmp_path):
    monkeypatch.setattr(config.Path, "home", lambda: tmp_path)
    assert config.config_path() == tmp_path / ".config" / "fairyctl" / "config.toml"


def test_xdg_config_home_is_respected(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert config.config_path() == tmp_path / "fairyctl" / "config.toml"


def test_environment_variable_overrides_path(monkeypatch, tmp_path):
    monkeypatch.setenv(config.CONFIG_ENV, str(tmp_path / "other.toml"))
    assert config.config_path() == tmp_path / "other.toml"


def test_missing_file_is_empty_config(tmp_path):
    assert config.load_config(tmp_path / "missing.toml") == {}


def test_load_config(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('address = "AA:BB:CC:DD:EE:FF"\n')
    assert config.load_config(path) == {"address": "AA:BB:CC:DD:EE:FF"}


def test_invalid_toml_names_the_file(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("address = ")
    with pytest.raises(config.ConfigError, match="config.toml"):
        config.load_config(path)


def test_light_address():
    assert config.light_address({"address": "AA:BB:CC:DD:EE:FF"}) == "AA:BB:CC:DD:EE:FF"
    assert config.light_address({}) is None
    with pytest.raises(config.ConfigError):
        config.light_address({"address": 42})
