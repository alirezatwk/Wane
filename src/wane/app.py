"""The event loop: compose a frame, draw it if it changed, wait for a key."""

from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass, field

from . import notify
from .canvas import INDEXED, PLAIN, TRUECOLOR, Canvas
from .duration import format_duration
from .geometry import CLOCKWISE, RING, STYLES, WEDGE, Face, draw_face
from .terminal import CLEAR, HOME, Terminal, decode_keys
from .theme import CHROME, DEFAULT_THEME, RGB, THEMES, Stop, mix, sample_theme
from .timer import Countdown

#: Used when the terminal will not say what its background is.
DEFAULT_BACKGROUND: RGB = (13, 14, 17)

#: How long the key hints linger after the last keypress.
HINT_LINGER = 4.0

#: Seconds per breath of the ring left behind when the timer is spent.
PULSE_PERIOD = 2.6

MIN_COLS = 12
MIN_ROWS = 5

_ERASE_LINE = "\x1b[K"

FULL_HINTS = "space pause · r reset · +/- 1m · d digits · s style · q quit"
SHORT_HINTS = "space pause · q quit"


@dataclass
class Options:
    """Everything the CLI can decide about a run."""

    duration: float
    style: str = WEDGE
    direction: str = CLOCKWISE
    theme: list[Stop] = field(default_factory=lambda: THEMES[DEFAULT_THEME])
    color: RGB | None = None
    size: float = 0.86
    aspect: float = 1.0
    fps: float = 10.0
    digits: bool = False
    label: str | None = None
    hints: bool = True
    bell: bool = False
    desktop: bool = False
    command: str | None = None
    exit_on_finish: bool = False
    background: RGB | None = None
    color_mode: str = "auto"


@dataclass
class _Session:
    """State the user can change while the timer runs."""

    last_input: float
    style: str
    digits: bool


def run(options: Options) -> int:
    """Run the timer to completion. Returns a process exit status."""
    with Terminal() as term:
        try:
            return _loop(term, options)
        except KeyboardInterrupt:
            return 130


def _loop(term: Terminal, options: Options) -> int:
    background = options.background
    if background is None:
        background = term.background_color() or DEFAULT_BACKGROUND
    mode = resolve_color_mode(options.color_mode)

    now = time.monotonic()
    countdown = Countdown(options.duration, now)
    session = _Session(last_input=now, style=options.style, digits=options.digits)

    finished_at: float | None = None
    frame_key: tuple | None = None
    size: tuple[int, int] | None = None
    interval = 1.0 / max(1.0, options.fps)

    while True:
        now = time.monotonic()

        current_size = term.size()
        if term.resized or current_size != size:
            term.resized = False
            size = current_size
            frame_key = None
            term.write(CLEAR)

        if finished_at is None and countdown.finished(now):
            finished_at = now
            _announce(options)
            if options.exit_on_finish:
                return 0

        key = _frame_key(size, countdown, options, session, now, finished_at)
        if key != frame_key:
            frame_key = key
            frame = _compose(size, countdown, options, session, now, finished_at, background, mode)
            term.write(HOME + frame)
            term.flush()

        keys = decode_keys(term.read(interval))
        if not keys:
            continue

        now = time.monotonic()
        session.last_input = now
        frame_key = None
        for pressed in keys:
            action = _handle(pressed, countdown, session, now, finished_at is not None)
            if action == "quit":
                return 0
            if action == "restart":
                finished_at = None


# -- input ----------------------------------------------------------------


def _handle(key: str, countdown: Countdown, session: _Session, now: float, done: bool) -> str | None:
    """Apply a keypress. Returns ``"quit"``, ``"restart"`` or ``None``."""
    lowered = key.lower()
    if lowered in ("q", "esc", "\x03", "\x04"):
        return "quit"

    if done:
        # Once the circle is gone almost everything dismisses it; only the keys
        # that put time back on the clock keep the session alive.
        if lowered == "r":
            countdown.reset(now)
            countdown.resume(now)
            return "restart"
        if key in ("+", "="):
            countdown.adjust(60.0, now)
            countdown.resume(now)
            return "restart"
        if key in (" ", "\r", "\n"):
            return "quit"
        return None

    if key == " " or lowered == "p":
        countdown.toggle(now)
    elif lowered == "r":
        countdown.reset(now)
    elif key in ("+", "="):
        countdown.adjust(60.0, now)
    elif key in ("-", "_"):
        countdown.adjust(-60.0, now)
    elif lowered == "d":
        session.digits = not session.digits
    elif lowered == "s":
        session.style = STYLES[(STYLES.index(session.style) + 1) % len(STYLES)]
    return None


def _announce(options: Options) -> None:
    if options.bell:
        notify.bell()
    if options.desktop:
        notify.desktop("wane", f"{options.label or 'timer'} finished")
    if options.command:
        notify.run_command(options.command)


# -- composition ----------------------------------------------------------


def _frame_key(
    size: tuple[int, int],
    countdown: Countdown,
    options: Options,
    session: _Session,
    now: float,
    finished_at: float | None,
) -> tuple:
    """A cheap fingerprint of everything visible.

    The wedge on a two-hour timer creeps by a fraction of a pixel per second, so
    quantising to sub-pixel steps lets the loop skip almost every redraw without
    any visible stutter.
    """
    columns, rows = size
    steps = max(64, int(6.0 * max(columns, rows * 2)))
    fraction = round(countdown.fraction(now) * steps)
    phase = 0
    if finished_at is not None:
        phase = int((now - finished_at) / PULSE_PERIOD * 48)
    return (
        columns,
        rows,
        fraction,
        phase,
        countdown.running,
        session.style,
        session.digits,
        _hints_visible(options, session, now),
        finished_at is not None,
        session.digits and format_duration(countdown.remaining(now)),
    )


def _hints_visible(options: Options, session: _Session, now: float) -> bool:
    return options.hints and (now - session.last_input) < HINT_LINGER


def _compose(
    size: tuple[int, int],
    countdown: Countdown,
    options: Options,
    session: _Session,
    now: float,
    finished_at: float | None,
    background: RGB,
    mode: str,
) -> str:
    columns, rows = size
    if columns < MIN_COLS or rows < MIN_ROWS:
        return _too_small(columns, rows)

    # The final column is left untouched: printing into it arms the terminal's
    # deferred wrap, which turns the next newline into a scroll on some emulators.
    canvas = Canvas(columns - 1, rows, background)
    fraction = countdown.fraction(now)
    fill = options.color or sample_theme(options.theme, 1.0 - fraction)

    face = Face.fit(
        0.0,
        2.0,
        float(canvas.cols),
        float((rows - 1) * 2),
        size=options.size,
        aspect=options.aspect,
    )

    if finished_at is None:
        draw_face(
            canvas,
            face,
            fraction,
            session.style,
            options.direction,
            fill,
            intensity=1.0 if countdown.running else 0.55,
        )
    else:
        breath = 0.5 + 0.5 * math.sin((now - finished_at) / PULSE_PERIOD * math.tau)
        draw_face(canvas, face, 1.0, RING, options.direction, fill, intensity=0.16 + 0.20 * breath)

    if options.label:
        canvas.centered_text(0, options.label, CHROME)

    if session.digits and finished_at is None:
        _draw_digits(canvas, rows, format_duration(countdown.remaining(now)), fill, background)

    status = _status(options, session, countdown, now, finished_at, canvas.cols)
    if status:
        canvas.centered_text(rows - 1, status[: canvas.cols], CHROME)

    return "\n".join(line + _ERASE_LINE for line in canvas.render(mode))


def _draw_digits(canvas: Canvas, rows: int, text: str, fill: RGB, background: RGB) -> None:
    """Write the remaining time across the middle of the face.

    Cells sitting on the disc are knocked out in the background colour; cells
    that have already been vacated are drawn in the fill colour instead, so the
    digits stay legible however far the circle has receded.
    """
    row = rows // 2
    start = (canvas.cols - len(text)) // 2
    for offset, char in enumerate(text):
        column = start + offset
        on_disc = canvas.cell_backdrop(row, column) is not None
        canvas.text(row, column, char, background if on_disc else mix(fill, background, 0.25))


def _status(
    options: Options,
    session: _Session,
    countdown: Countdown,
    now: float,
    finished_at: float | None,
    columns: int,
) -> str:
    if finished_at is not None:
        return "done · r again · q quit"
    if not countdown.running:
        return "paused · space resume"
    if _hints_visible(options, session, now):
        return FULL_HINTS if columns >= len(FULL_HINTS) + 2 else SHORT_HINTS
    return ""


def _too_small(columns: int, rows: int) -> str:
    message = "wane needs more room"[: max(0, columns - 1)]
    lines = [_ERASE_LINE] * rows
    if rows:
        lines[rows // 2] = message + _ERASE_LINE
    return "\n".join(lines)


# -- capability detection -------------------------------------------------


def resolve_color_mode(requested: str = "auto") -> str:
    """Pick a rendering back-end, honouring ``NO_COLOR`` and ``COLORTERM``."""
    if requested != "auto":
        return requested
    if os.environ.get("NO_COLOR"):
        return PLAIN
    if os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return TRUECOLOR
    term = os.environ.get("TERM", "")
    if not term or term == "dumb":
        return PLAIN
    if "direct" in term:
        return TRUECOLOR
    return INDEXED
