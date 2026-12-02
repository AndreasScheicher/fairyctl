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


def test_distance_goes_round_the_hue_circle():
    assert streaming.distance(10, 10) == 0
    assert streaming.distance(0, 178) == 2  # 0 and 356 degrees
    assert streaming.distance(0, 90) == 90  # half way round, the furthest two hues get
    assert streaming.distance(0, curtain.PIXEL_HUE_MAX) == 0  # 360 degrees is 0
    assert streaming.distance(5, curtain.PIXEL_OFF) == streaming.FAR
    assert streaming.distance(curtain.PIXEL_WHITE, curtain.PIXEL_OFF) == streaming.FAR


def test_budget_sends_everything_that_fits():
    shown, target = [0, 0, 0], [0, 5, 7]
    assert streaming.budget_pixels(shown, target, 5, [0, 0, 0]) == {1: 5, 2: 7}


def test_budget_sends_the_furthest_pixels_first():
    shown = [0, 0, 0, 0]
    target = [3, curtain.PIXEL_OFF, 40, 1]
    assert streaming.budget_pixels(shown, target, 2, [0] * 4) == {1: curtain.PIXEL_OFF, 2: 40}


def test_waiting_lifts_a_small_change():
    shown, target = [0, 0], [10, 30]
    assert streaming.budget_pixels(shown, target, 1, [0, 0]) == {1: 30}
    assert streaming.budget_pixels(shown, target, 1, [3, 0]) == {0: 10}  # 10 x 4 beats 30


def stripes(offset: int) -> list:
    """Every pixel lit, with hues shifting 20 degrees (plainly visible) each frame."""
    return [[hue(((x + y) * 4 + offset * 20) % 360) for x in range(20)] for y in range(20)]


def test_a_busy_frame_keeps_to_the_budget_and_the_rest_follows():
    session = streaming.Session(now=0, rate=20)  # at 10 fps: two packets a frame
    session.packets(stripes(0), now=0)  # first frame in full: busy for 0.3 s
    target = curtain.pixel_bytes(stripes(1))  # all 400 pixels change
    sizes = [len(session.packets(stripes(1), now=tick / 10)) for tick in range(1, 7)]
    assert sizes == [0, 0, 2, 2, 1, 1]  # two skipped while busy, then 158 + 158 + 79 + 5
    assert session.showing == target


def test_no_pixel_waits_forever():
    session = streaming.Session(now=0, rate=10)
    first = picture()
    first[19][19] = hue(0)
    session.packets(first, now=0)
    last = curtain.pixel_index(19, 19)
    for frame in range(1, 100):
        grid = stripes(frame * 45)  # big changes everywhere, every frame
        grid[19][19] = hue(2)  # and one tiny one that stays
        session.packets(grid, now=0.6 + 0.1 * frame)
        if session.showing[last] == curtain.pixel_byte(*hue(2)):
            return
    pytest.fail("the small change never went out")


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
    assert not pacer.ready(2.5)  # the reply is overdue: wait for it
    pacer.replied(3.5)  # 1.5 s behind
    assert pacer.rate < faster
    assert pacer.ready(3.5)  # everything up to the probe is done


def test_pacer_gives_up_on_a_missing_reply_and_ignores_it_if_it_comes():
    pacer = streaming.Pacer(20, now=0)
    pacer.probing(1.0)
    assert not pacer.ready(2.0)  # overdue: waiting
    assert pacer.ready(1.0 + streaming.PROBE_TIMEOUT + 0.1)  # given up on: slow
    assert pacer.rate < 20
    slower = pacer.rate
    pacer.probing(5.0)
    pacer.replied(5.05)  # the late reply to the first probe, not this one
    assert pacer.rate == slower
    assert pacer.probe_sent == 5.0
    pacer.replied(5.1)  # this probe's reply, on time
    assert pacer.rate > slower


def test_pacer_stays_within_bounds():
    pacer = streaming.Pacer(streaming.MAX_RATE, now=0)
    pacer.probing(0)
    pacer.replied(0)
    assert pacer.rate == streaming.MAX_RATE
    pacer = streaming.Pacer(streaming.MIN_RATE, now=0)
    pacer.probing(0)
    pacer.replied(10)
    assert pacer.rate == streaming.MIN_RATE


def test_summary_counts_skipped_and_partial_frames():
    session = streaming.Session(now=0, rate=20)
    assert session.summary() == "No frames streamed."
    session.packets(stripes(0), now=0)  # 6 packets: busy for 0.3 s
    for tick in range(1, 6):
        session.packets(stripes(1), now=tick / 10)
    summary = session.summary()
    assert summary.startswith("Shown 4 of 6 frames, 8.0 a second: 2 skipped while the light")
    assert "3 over budget" in summary  # 158 of 400 pixels, then 316, then 395
    assert "2.8 packets a frame" in summary  # (6 + 2 + 2 + 1) / 4


def test_a_reply_on_time_behind_a_queue_counts_as_quick():
    """At 5 packets a second, a reply 0.45 s after the probe is on time when two
    packets (the frame's and the probe) were ahead of it."""
    pacer = streaming.Pacer(5, now=0)
    pacer.sent(2, now=0)
    pacer.probing(0)
    pacer.replied(0.45)
    assert pacer.rate > 5


def test_a_reply_late_behind_a_queue_counts_as_slow():
    pacer = streaming.Pacer(20, now=0)
    pacer.sent(2, now=0)  # due at 0.1 s
    pacer.probing(0)
    pacer.replied(0.8)
    assert pacer.rate < 20


def test_subtle_changes_only_fill_room_in_packets_going_out():
    shown = [0] * 100
    target = [0] * 100
    target[0] = 40  # plainly visible: one packet
    for i in range(1, 100):
        target[i] = 1  # 2 degrees: subtle
    send = streaming.budget_pixels(shown, target, 500, [0] * 100)
    assert len(send) == curtain.PIXELS_PER_PACKET  # the visible one and 78 subtle
    assert send[0] == 40


def test_subtle_changes_alone_wait_then_go():
    shown, target = [0, 0], [1, 2]
    assert streaming.budget_pixels(shown, target, 100, [0, 0]) == {}
    waited = [streaming.PATIENCE, 0]
    assert streaming.budget_pixels(shown, target, 100, waited) == {0: 1, 1: 2}  # one packet


def test_a_still_picture_ends_up_exact():
    session = streaming.Session(now=0, rate=100)
    session.packets(stripes(0), now=0)
    nudged = [[hue((x + y) * 4 + 2) for x in range(20)] for y in range(20)]  # 2 degrees
    target = curtain.pixel_bytes(nudged)
    sent = [len(session.packets(nudged, now=k / 10)) for k in range(1, 12)]
    assert sent[: streaming.PATIENCE] == [0] * streaming.PATIENCE  # not worth a packet yet
    assert session.showing == target


def test_a_frame_gets_more_than_one_packet_only_for_plain_changes():
    """Each packet shows the moment it comes, so a second one in a frame looks like a
    stutter: it goes out only for about a packet's worth of changes that plainly show."""
    shown = [0] * 400
    small = [streaming.CLEAR - 1] * 400  # visible, but not plainly: one packet
    assert len(streaming.budget_pixels(shown, small, 400, [0] * 400)) == curtain.PIXELS_PER_PACKET
    big = [45] * 120 + [0] * 280  # a packet and a half of plain changes: two
    assert len(streaming.budget_pixels(shown, big, 400, [0] * 400)) == 120
