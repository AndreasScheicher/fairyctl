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


PLACES = {
    "weather": {
        "latitude": 52,
        "longitude": 4.5,
        "places": {"rome": {"latitude": 41.9, "longitude": 12.5, "flag": "it"}},
    }
}


def test_home_is_the_weather_section():
    assert config.weather_place(PLACES) == config.Place(52.0, 4.5)


def test_other_places_have_their_own_section():
    assert config.weather_place(PLACES, "rome") == config.Place(41.9, 12.5, "it")


def test_an_unknown_place_lists_the_configured_ones():
    with pytest.raises(config.ConfigError, match=r"\[weather\.places\.oslo\].*rome"):
        config.weather_place(PLACES, "oslo")


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {"weather": {"latitude": 52}},
        {"weather": "here"},
        {"weather": {"latitude": 52, "longitude": 4, "flag": 31}},
    ],
)
def test_weather_place_errors(settings):
    with pytest.raises(config.ConfigError, match=r"\[weather\]"):
        config.weather_place(settings)


def test_a_broken_place_is_named():
    settings = {"weather": {"latitude": 52, "longitude": 4, "places": {"rome": {"latitude": 4}}}}
    with pytest.raises(config.ConfigError, match=r"\[weather\.places\.rome\]"):
        config.weather_place(settings, "rome")


def test_tram_stop():
    assert config.tram_stop({"tram": {"stop": "30001234"}}) == "30001234"


@pytest.mark.parametrize("settings", [{}, {"tram": {}}, {"tram": {"stop": 30001234}}])
def test_tram_stop_errors(settings):
    with pytest.raises(config.ConfigError, match=r"\[tram\]"):
        config.tram_stop(settings)


def test_weather_places_lists_the_other_places():
    assert config.weather_places(PLACES) == ["rome"]
    assert config.weather_places({}) == []


def test_cycle_settings():
    assert config.cycle_settings({}) == (None, None)
    settings = {"cycle": {"places": ["home", "rome"], "seconds": 90}}
    assert config.cycle_settings(settings) == (["home", "rome"], 90.0)


@pytest.mark.parametrize(
    "section",
    [{"places": "rome"}, {"places": []}, {"places": [1]}, {"seconds": 0}, {"seconds": "long"}],
)
def test_cycle_settings_errors(section):
    with pytest.raises(config.ConfigError, match=r"\[cycle\]"):
        config.cycle_settings({"cycle": section})
