import asyncio

import pytest

from fairyctl import cycle


def test_home_comes_back_between_the_other_places():
    assert cycle.default_order(["oslo", "rome"]) == ["home", "oslo", "home", "rome"]
    assert cycle.default_order([]) == ["home"]


def run(show, order, **options):
    log, waits = [], []

    async def sleep(seconds):
        waits.append(seconds)

    asyncio.run(cycle.run(show, order, sleep=sleep, log=log.append, **options))
    return log, waits


def test_places_take_turns_for_the_given_rounds():
    shown = []

    async def show(name):
        shown.append(name)
        return f"{name} is fine"

    log, waits = run(show, ["home", "rome"], seconds=90, rounds=2)
    assert shown == ["home", "rome", "home", "rome"]
    assert waits == [90] * 4
    assert "rome: rome is fine" in log[1]


def test_a_failing_place_is_logged_and_skipped():
    async def show(name):
        if name == "rome":
            raise OSError("light out of range")
        return "fine"

    log, waits = run(show, ["home", "rome"], seconds=90, rounds=1, errors=(OSError,))
    assert waits == [90, cycle.RETRY_SECONDS]
    assert "rome: failed (OSError: light out of range)" in log[1]


def test_unexpected_errors_are_not_swallowed():
    async def show(name):
        raise KeyError(name)

    with pytest.raises(KeyError):
        run(show, ["home"], rounds=1, errors=(OSError,))
