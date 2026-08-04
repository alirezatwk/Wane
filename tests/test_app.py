import re

import pytest

from wane.app import (
    FULL_HINTS,
    HINT_LINGER,
    Options,
    _compose,
    _frame_key,
    _handle,
    _Session,
    resolve_color_mode,
)
from wane.canvas import INDEXED, PLAIN, TRUECOLOR
from wane.geometry import STYLES
from wane.timer import Countdown

ESCAPES = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

DURATION = 600.0


def visible(frame):
    return ESCAPES.sub("", frame)


def has_ink(frame):
    return any(glyph in frame for glyph in "▀▄█")


def build(**overrides):
    options = Options(duration=DURATION, **overrides)
    countdown = Countdown(options.duration, now=0.0)
    session = _Session(last_input=0.0, style=options.style, digits=options.digits)
    return options, countdown, session


def compose(size=(80, 16), now=0.0, finished_at=None, mode=TRUECOLOR, prepare=None, **overrides):
    options, countdown, session = build(**overrides)
    if prepare is not None:
        prepare(countdown, session)
    return _compose(size, countdown, options, session, now, finished_at, (0, 0, 0), mode)


# -- frame shape ----------------------------------------------------------


@pytest.mark.parametrize("size", [(80, 16), (40, 10), (200, 50), (13, 6)])
def test_a_frame_has_exactly_one_line_per_row(size):
    assert len(compose(size).split("\n")) == size[1]


@pytest.mark.parametrize("size", [(80, 16), (40, 10), (13, 6)])
def test_no_line_reaches_the_final_column(size):
    """Printing into the last cell arms a deferred wrap and scrolls the screen."""
    columns = size[0]
    for line in visible(compose(size)).split("\n"):
        assert len(line) <= columns - 1


def test_a_frame_carries_no_stray_carriage_returns():
    assert "\r" not in compose()


def test_a_tiny_window_says_so_instead_of_drawing():
    assert "wane" in visible(compose((10, 4)))


def test_the_circle_is_drawn_by_default():
    assert has_ink(compose())


def test_an_empty_timer_leaves_only_the_afterglow_ring():
    spent = compose(now=DURATION + 1.0, finished_at=DURATION)
    assert "done" in visible(spent)
    assert has_ink(spent)  # the ring is still breathing


# -- what the frame says --------------------------------------------------


def test_hints_show_at_first_and_then_get_out_of_the_way():
    assert FULL_HINTS in visible(compose(now=0.0))
    assert FULL_HINTS not in visible(compose(now=HINT_LINGER + 1.0))


def test_hints_can_be_switched_off_entirely():
    assert FULL_HINTS not in visible(compose(now=0.0, hints=False))


def test_a_narrow_window_gets_the_short_hints():
    text = visible(compose((40, 12), now=0.0))
    assert FULL_HINTS not in text
    assert "q quit" in text


def test_pausing_is_always_announced_even_once_the_hints_have_gone():
    text = visible(compose(now=HINT_LINGER + 10.0, prepare=lambda timer, _: timer.pause(1.0)))
    assert "paused" in text


def test_the_label_sits_above_the_circle():
    lines = visible(compose(label="second draft")).split("\n")
    assert "second draft" in lines[0]


def test_digits_appear_only_when_asked_for():
    assert "10:00" in visible(compose(digits=True))
    assert "10:00" not in visible(compose())


def test_digits_stay_legible_once_the_disc_has_receded():
    """Late on, the digits overhang the empty area and must still be drawn."""
    assert "0:30" in visible(compose(now=DURATION - 30.0, digits=True))


# -- redraw throttling ----------------------------------------------------


def test_sub_pixel_movement_does_not_force_a_redraw():
    options, countdown, session = build()
    size = (80, 16)
    assert _frame_key(size, countdown, options, session, 0.0, None) == _frame_key(
        size, countdown, options, session, 0.002, None
    )


def test_visible_movement_does_force_a_redraw():
    options, countdown, session = build()
    size = (80, 16)
    assert _frame_key(size, countdown, options, session, 0.0, None) != _frame_key(
        size, countdown, options, session, 60.0, None
    )


@pytest.mark.parametrize(
    "change",
    [
        lambda timer, session: timer.pause(1.0),
        lambda timer, session: setattr(session, "digits", True),
        lambda timer, session: setattr(session, "style", "ring"),
    ],
)
def test_state_changes_force_a_redraw(change):
    options, countdown, session = build()
    size = (80, 16)
    before = _frame_key(size, countdown, options, session, 1.0, None)
    change(countdown, session)
    assert _frame_key(size, countdown, options, session, 1.0, None) != before


def test_the_ring_keeps_animating_after_the_timer_is_spent():
    options, countdown, session = build()
    size = (80, 16)
    first = _frame_key(size, countdown, options, session, DURATION, DURATION)
    later = _frame_key(size, countdown, options, session, DURATION + 0.5, DURATION)
    assert first != later


# -- keys -----------------------------------------------------------------


@pytest.mark.parametrize("key", ["q", "Q", "esc", "\x03", "\x04"])
def test_quit_keys(key):
    _, countdown, session = build()
    assert _handle(key, countdown, session, 1.0, done=False) == "quit"


def test_space_pauses_and_resumes():
    _, countdown, session = build()
    _handle(" ", countdown, session, 1.0, done=False)
    assert not countdown.running
    _handle(" ", countdown, session, 1.0, done=False)
    assert countdown.running


def test_r_refills_the_circle():
    _, countdown, session = build()
    _handle("r", countdown, session, 300.0, done=False)
    assert countdown.remaining(300.0) == DURATION


def test_plus_and_minus_move_by_a_minute():
    _, countdown, session = build()
    _handle("+", countdown, session, 0.0, done=False)
    assert countdown.remaining(0.0) == DURATION + 60
    _handle("-", countdown, session, 0.0, done=False)
    assert countdown.remaining(0.0) == DURATION


def test_d_toggles_the_digits():
    _, countdown, session = build()
    _handle("d", countdown, session, 0.0, done=False)
    assert session.digits is True


def test_s_cycles_through_the_styles_and_wraps():
    _, countdown, session = build()
    for expected in STYLES[1:] + STYLES[:1]:
        _handle("s", countdown, session, 0.0, done=False)
        assert session.style == expected


def test_unknown_keys_do_nothing():
    _, countdown, session = build()
    assert _handle("z", countdown, session, 0.0, done=False) is None
    assert countdown.running


@pytest.mark.parametrize("key", [" ", "\r", "\n", "q"])
def test_the_done_screen_is_dismissed(key):
    _, countdown, session = build()
    assert _handle(key, countdown, session, DURATION, done=True) == "quit"


def test_the_done_screen_can_be_restarted():
    _, countdown, session = build()
    assert _handle("r", countdown, session, DURATION, done=True) == "restart"
    assert countdown.running
    assert countdown.remaining(DURATION) == DURATION


def test_adding_a_minute_revives_the_done_screen():
    _, countdown, session = build()
    assert _handle("+", countdown, session, DURATION, done=True) == "restart"
    assert countdown.remaining(DURATION) == 60


def test_other_keys_leave_the_done_screen_alone():
    _, countdown, session = build()
    assert _handle("d", countdown, session, DURATION, done=True) is None


# -- capability detection -------------------------------------------------


def test_explicit_colour_mode_wins():
    assert resolve_color_mode("none") == PLAIN


def test_no_color_is_honoured(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("COLORTERM", "truecolor")
    assert resolve_color_mode() == PLAIN


def test_colorterm_unlocks_truecolour(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("COLORTERM", "truecolor")
    assert resolve_color_mode() == TRUECOLOR


@pytest.mark.parametrize(
    ("term", "expected"),
    [("xterm-256color", INDEXED), ("screen", INDEXED), ("dumb", PLAIN), ("", PLAIN)],
)
def test_falls_back_to_the_term_entry(monkeypatch, term, expected):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("COLORTERM", raising=False)
    monkeypatch.setenv("TERM", term)
    assert resolve_color_mode() == expected


def test_plain_mode_frames_contain_no_colour():
    assert "\x1b[38" not in compose(mode=PLAIN)
