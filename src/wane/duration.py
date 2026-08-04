"""Parsing and formatting of human-friendly durations."""

from __future__ import annotations

import math
import re

MAX_SECONDS = 100 * 3600

_UNITS = {
    "h": 3600.0,
    "hr": 3600.0,
    "hrs": 3600.0,
    "hour": 3600.0,
    "hours": 3600.0,
    "m": 60.0,
    "min": 60.0,
    "mins": 60.0,
    "minute": 60.0,
    "minutes": 60.0,
    "s": 1.0,
    "sec": 1.0,
    "secs": 1.0,
    "second": 1.0,
    "seconds": 1.0,
}

# The unit a bare number inherits when it trails a larger one, so that "1h30"
# means an hour and a half rather than an error.
_NEXT_SMALLER = {3600.0: 60.0, 60.0: 1.0, 1.0: None}

_TOKEN = re.compile(r"\s*(\d+(?:\.\d+)?)\s*([a-z]*)")
_CLOCK = re.compile(r"^\s*(\d+):([0-5]?\d)(?::([0-5]?\d))?\s*$")


class DurationError(ValueError):
    """Raised when a duration string cannot be understood."""


def parse_duration(text: str) -> float:
    """Parse a duration into seconds.

    Accepts unit-suffixed forms (``90s``, ``25m``, ``1h30m``, ``1h30``), clock
    forms (``25:00``, ``1:30:00``) and a bare number, which is read as minutes.
    """
    raw = text.strip().lower()
    if not raw:
        raise DurationError("empty duration")

    clock = _CLOCK.match(raw)
    if clock:
        first, second, third = clock.groups()
        if third is None:
            total = int(first) * 60 + int(second)
        else:
            total = int(first) * 3600 + int(second) * 60 + int(third)
        return _validate(float(total), raw)

    total = 0.0
    seen = False
    previous: float | None = None
    position = 0
    while position < len(raw):
        token = _TOKEN.match(raw, position)
        if not token:
            raise DurationError(f"cannot parse duration: {text!r}")
        amount, suffix = token.group(1), token.group(2)
        if suffix:
            if suffix not in _UNITS:
                raise DurationError(f"unknown unit {suffix!r} in {text!r}")
            unit = _UNITS[suffix]
        elif previous is None:
            unit = 60.0  # a lone number is minutes
        else:
            unit = _NEXT_SMALLER[previous]
            if unit is None:
                raise DurationError(f"trailing number without a unit in {text!r}")
        total += float(amount) * unit
        previous = unit
        seen = True
        position = token.end()

    if not seen:
        raise DurationError(f"cannot parse duration: {text!r}")
    return _validate(total, raw)


def _validate(seconds: float, raw: str) -> float:
    if seconds <= 0:
        raise DurationError(f"duration must be positive: {raw!r}")
    if seconds > MAX_SECONDS:
        raise DurationError(f"duration must be under {MAX_SECONDS // 3600} hours: {raw!r}")
    return seconds


def format_duration(seconds: float) -> str:
    """Render seconds as ``m:ss`` (or ``h:mm:ss``), rounded up.

    Rounding up means the display only reaches ``0:00`` when the timer is
    genuinely spent, rather than for the whole final second.
    """
    whole = max(0, int(math.ceil(seconds - 1e-9)))
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"
