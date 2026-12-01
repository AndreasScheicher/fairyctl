"""The pure part of streaming: pacing and which packets each frame needs."""

import pytest

from fairyctl import streaming
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, hue


def picture(lit: int = 0) -> list:
    """All off but the first `lit` pixels of the top row, which are red."""
    grid = [[OFF] * 20 for _ in range(20)]
    for x in range(lit):
        grid[0][x] = hue(0)
    return grid


def test_first_frame_goes_in_full_then_only_changes():
    session = streaming.Session(now=0, rate=100)
    first = session.packets(picture(), now=0)
    assert len(first) == len(curtain.pixel_packets(dict.fromkeys(range(400), 0)))
    second = session.packets(picture(lit=1), now=1)
    assert second[0] == curtain.pixel_packets({0: 0})[0]
    assert session.shown == 2


def test_frames_are_skipped_while_the_light_is_busy():
    session = streaming.Session(now=0, rate=10)
    session.packets(picture(), now=0)  # six packets: busy for 0.6 s
    assert session.packets(picture(lit=1), now=0.3) == []
    later = session.packets(picture(lit=2), now=0.7)  # a change from the last one shown
    assert later == curtain.pixel_packets({0: 0, 20: 0})
    assert session.shown == 2


def test_probes_ride_along_and_replies_end_them():
    session = streaming.Session(now=0, rate=30)
    session.packets(picture(), now=0)
    packets = session.packets(picture(lit=1), now=streaming.PROBE_INTERVAL)
    assert packets[-1] == hf.info_request()
    session.notified(bytes.fromhex("aa0100ab"), now=1.05)  # not an info reply
    assert session.pacer.probe_sent is not None
    session.notified(streaming.INFO_REPLY + bytes(6), now=1.05)
    assert session.pacer.probe_sent is None
    assert session.pacer.rate > 30


def test_session_needs_a_positive_rate():
    with pytest.raises(ValueError):
        streaming.Session(now=0, rate=0)


def test_pacer_speeds_up_on_quick_replies_and_backs_off_on_slow_ones():
    pacer = streaming.Pacer(20, now=0)
    pacer.probing(1.0)
    pacer.replied(1.1)  # 100 ms: keeping up
    assert pacer.rate > 20
    faster = pacer.rate
    pacer.probing(2.0)
    pacer.replied(3.5)  # 1.5 s behind
    assert pacer.rate < faster
    assert not pacer.ready(4.0)  # waits for the backlog to clear
    assert pacer.ready(5.0)


def test_pacer_counts_a_missing_reply_as_slow():
    pacer = streaming.Pacer(20, now=0)
    pacer.probing(1.0)
    assert not pacer.want_probe(2.0)  # still waiting
    assert pacer.want_probe(1.0 + streaming.PROBE_TIMEOUT + 0.1)
    assert pacer.rate < 20


def test_pacer_stays_within_bounds():
    pacer = streaming.Pacer(streaming.MAX_RATE, now=0)
    pacer.probing(0)
    pacer.replied(0)
    assert pacer.rate == streaming.MAX_RATE
    pacer = streaming.Pacer(streaming.MIN_RATE, now=0)
    pacer.probing(0)
    pacer.replied(10)
    assert pacer.rate == streaming.MIN_RATE
