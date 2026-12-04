"""Which button on the light's own remote was pressed, from the status it sends.

The light doesn't say which button was pressed, only its state afterwards (see
docs/protocol.md, command 01). While fairyctl streams, the light reports scene 201,
so a press is told by what changed:

- brightness down or up: LEFT or RIGHT (menu.LEFT, menu.RIGHT)
- nothing at all: OK (the speed buttons and the 4-way arrows send this)
- power: OFF or ON
- the timer: ignored (the timer buttons only flash)
- another scene, colour or music: a shortcut button, by the number the light
  reports; the light then plays its own animation until our stream starts again

Each brightness press really dims or brightens the light, and at 25 % or 100 % a
press past the limit would look like OK. So after every one the player sets the
brightness back to HOME_BRIGHTNESS (RESET, one packet: curtain.live_brightness).
"""

from __future__ import annotations

from fairyctl import icons, menu
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.protocol import Mode, Status

OURS = 201  # the scene the light reports while it shows fairyctl's pixels
HOME_BRIGHTNESS = 70  # streams start here: room for presses both ways
OFF, ON, TIMER = "off", "on", "timer"

# Shortcut buttons, by the scene the light switches to from 201, and the menu
# category each opens. Up and Santa (and rainbow cycle) all report scene 1.
SHORTCUTS = {
    1: "Christmas",  # Santa
    200: "Earth",  # down arrow
    7: "Space",  # pumpkin
    18: "Favourites",  # heart
    58: "Maths",  # T
    64: "Life",  # paw
    68: "Computing",  # chip
    116: "Ambient",  # fireworks
    124: "Machines",  # shop
}
PALETTE, MUSIC = "Physics", "Quantum"  # the colour palette and music buttons


class Reader:
    """Reads presses from the statuses in turn. `brightness` is what the stream was
    started with, and must be set again whenever the player starts a stream."""

    def __init__(self, brightness: int = HOME_BRIGHTNESS) -> None:
        self.brightness = brightness
        self._on = True
        self._timer: int | None = None

    def press(self, status: Status) -> str | None:
        """LEFT, RIGHT, OK, OFF, ON, TIMER, a category name for a shortcut, or None
        for a scene of the light's own that no shortcut gives."""
        was_on, self._on = self._on, status.on
        timer_changed = self._timer is not None and status.timer != self._timer
        self._timer = status.timer
        if not status.on:
            return OFF
        if not was_on:
            return ON
        if status.mode is Mode.COLOUR:
            return PALETTE
        if status.mode is Mode.MUSIC:
            return MUSIC
        if status.mode is not Mode.SCENE or status.scene != OURS:
            return SHORTCUTS.get(status.scene) if status.scene is not None else None
        if timer_changed:
            return TIMER
        before, self.brightness = self.brightness, status.brightness or self.brightness
        if self.brightness < before:
            return menu.LEFT
        if self.brightness > before:
            return menu.RIGHT
        return menu.OK


def ours(status: Status) -> bool:
    """Whether the light still shows our stream."""
    return status.on and status.mode is Mode.SCENE and status.scene == OURS


# What the player does with its stream: nothing, stop it (the light is off), start
# it again (our picture back), or send RESET_PACKET to set the brightness back.
KEEP, STOP, RESTART, RESET = "keep", "stop", "restart", "reset"
RESET_PACKET = curtain.live_brightness(HOME_BRIGHTNESS)


def steer(
    the_menu: menu.Menu, reader: Reader, status: Status, now: float
) -> tuple[str | None, str]:
    """Steer the menu with a status from the light: (what was pressed, what to do
    with the stream). RESTART when the light shows something of its own or comes
    back on, RESET after a brightness step (the reader then expects HOME_BRIGHTNESS
    again). After a RESTART the player must set `reader.brightness` to the
    brightness it starts with."""
    pressed = reader.press(status)
    if pressed == OFF:
        return pressed, STOP
    if pressed in menu.BUTTONS:
        the_menu.press(pressed, now)
    elif pressed in icons.COLOURS:
        the_menu.jump(pressed, now)
    if pressed == ON or not ours(status):
        return pressed, RESTART
    if pressed in (menu.LEFT, menu.RIGHT):
        reader.brightness = HOME_BRIGHTNESS
        return pressed, RESET
    return pressed, KEEP
