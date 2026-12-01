import json
import zipfile

import pytest

from fairyctl import catalog, cli, drawing
from fairyctl.app import bridge, server
from fairyctl.drawing import PIXEL_OFF, PIXEL_WHITE, Drawing, DrawingError
from fairyctl.drivers import hello_fairy_curtain as curtain

BLANK = (PIXEL_OFF,) * 400


def frame(**pixels: int) -> tuple[int, ...]:
    """A frame with a few pixels set, given as x_y=pixel."""
    cells = list(BLANK)
    for key, value in pixels.items():
        x, y = (int(n) for n in key[1:].split("_"))
        cells[y * 20 + x] = value
    return tuple(cells)


def test_json_round_trip_keeps_every_pixel():
    art = Drawing("Test", (frame(p0_0=0, p19_19=PIXEL_WHITE), frame(p5_7=115)), speed=60, by="me")
    assert drawing.loads(art.dumps()) == art


def test_every_colour_survives_a_round_trip():
    pixels = tuple(range(drawing.HUES)) + (PIXEL_WHITE,) * (400 - drawing.HUES)
    art = Drawing("All hues", (pixels,))
    assert drawing.loads(art.dumps()) == art


def test_common_colours_get_readable_letters():
    data = Drawing("Letters", (frame(p0_0=0, p1_0=25, p2_0=115, p3_0=PIXEL_WHITE),)).to_json()
    assert data["palette"] == {"r": 0, "y": 50, "b": 230, "w": "white"}
    assert data["frames"][0][0].startswith("rybw.")


def test_unused_colours_stay_out_of_the_palette():
    assert Drawing("Dark", (BLANK,)).to_json()["palette"] == {}


def test_grids_show_exactly_the_stored_pixel_bytes():
    pixels = tuple(range(drawing.HUES)) + (PIXEL_WHITE, PIXEL_OFF) * 110
    grid = Drawing("Bytes", (pixels,)).grids()[0]
    shown = [curtain.pixel_byte(*rgb) for row in grid for rgb in row]
    assert tuple(shown) == pixels


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.update(frames=[d["frames"][0][:19]]), "rows"),
        (lambda d: d.update(frames=d["frames"] * 9), "frames"),
        (lambda d: d["frames"][0].__setitem__(0, "z" * 20), "palette"),
        (lambda d: d["palette"].update(y=51), "steps"),
        (lambda d: d["palette"].update(y="pink"), "hue"),
        (lambda d: d.update(name=""), "name"),
        (lambda d: d.update(speed=101), "speed"),
        (lambda d: d.pop("frames"), "frames"),
    ],
)
def test_bad_drawings_are_refused(change, message):
    data = Drawing("Fine", (frame(p0_0=25),)).to_json()
    change(data)
    with pytest.raises(DrawingError, match=message):
        drawing.from_json(data)


def test_slug_makes_a_file_name():
    assert Drawing("My Cat: Mittens!", (BLANK,)).slug == "my-cat-mittens"
    assert Drawing("???", (BLANK,)).slug == "drawing"


def test_library_drawings_are_valid_tidy_and_in_the_catalog():
    library = drawing.load_folder(drawing.LIBRARY)
    assert library
    for name, art in library.items():
        path = drawing.LIBRARY / f"{name}.json"
        assert path.read_text(encoding="utf-8") == art.dumps()  # as the editor writes it
        assert catalog.ITEMS[f"drawings/{name}"].name == art.name


def test_issue_body_gives_the_drawing_and_credit():
    art = Drawing("Star", (frame(p9_9=25),), speed=50)
    body = (
        f"### Drawing\n\n```json\n{art.dumps()}```\n\n### Credit\n\nAda\n\n"
        "### Permission\n\n- [X] I made this drawing myself"
    )
    assert drawing.from_issue(body) == Drawing("Star", art.frames, 50, "Ada")
    no_credit = body.replace("Ada", "_No response_")
    assert drawing.from_issue(no_credit).by == ""


def test_issue_without_a_drawing_is_refused():
    with pytest.raises(DrawingError):
        drawing.from_issue("### Drawing\n\nmy drawing is attached")


# The CLI -------------------------------------------------------------------------


@pytest.fixture
def private(monkeypatch, tmp_path):
    """A config folder with no real user data; its drawings/ is the private folder."""
    monkeypatch.setenv(cli.config.CONFIG_ENV, str(tmp_path / "config.toml"))
    monkeypatch.delenv(cli.ADDRESS_ENV, raising=False)
    folder = tmp_path / "drawings"
    folder.mkdir()
    return folder


def test_cli_lists_library_and_private_drawings(private, capsys):
    (private / "mine.json").write_text(Drawing("Mine", (BLANK,)).dumps(), encoding="utf-8")
    assert cli.main(["drawing"]) == 0
    out = capsys.readouterr().out
    assert "wink" in out
    assert "mine" in out


def test_cli_previews_a_library_drawing(private, capsys):
    assert cli.main(["drawing", "wink", "--preview"]) == 0
    assert "█" in capsys.readouterr().out


def test_private_drawings_come_before_the_library(private):
    (private / "wink.json").write_text(Drawing("My wink", (BLANK,)).dumps(), encoding="utf-8")
    assert cli.find_drawing("wink").name == "My wink"


def test_unknown_drawing_is_an_error(private):
    with pytest.raises(SystemExit):
        cli.main(["drawing", "no-such-drawing", "--preview"])


# The web app's bridge ---------------------------------------------------------------


def test_editor_frames_save_and_open_again():
    frames = [list(frame(p1_1=10, p2_2=PIXEL_WHITE)), list(BLANK)]
    text = bridge.save_drawing("Saved", 70, "", json.dumps(frames))
    opened = json.loads(bridge.open_drawing(text))
    assert opened["pixels"] == frames
    assert opened["drawing"]["speed"] == 70


def test_saving_bad_frames_is_refused():
    with pytest.raises(DrawingError):
        bridge.save_drawing("Short", 40, "", json.dumps([[0] * 10]))


def test_a_drawing_becomes_an_item_that_can_be_sent():
    text = Drawing("Send me", (frame(p0_0=0), frame(p1_1=0))).dumps()
    item = json.loads(bridge.drawing_item(text, "mine/abc", "Mine"))
    assert (item["name"], item["group"], len(item["frames"])) == ("Send me", "Mine", 2)
    assert json.loads(bridge.upload("mine/abc", 100, 40))


def test_library_drawing_is_its_file():
    assert json.loads(bridge.library_drawing("wink"))["name"] == "Wink"


def test_site_zip_carries_the_library(tmp_path):
    server.build(tmp_path)
    with zipfile.ZipFile(tmp_path / server.ZIP_NAME) as archive:
        assert "fairyctl/drawings/wink.json" in archive.namelist()
