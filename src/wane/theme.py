"""Colour ramps for the face.

A theme is a list of stops keyed by *elapsed* fraction — 0.0 when the timer is
untouched, 1.0 when it is spent — so the disc can drift towards a warmer hue as
it empties without ever showing a number.
"""

from __future__ import annotations

import re

RGB = tuple[int, int, int]
Stop = tuple[float, RGB]

_HEX = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})$")


class ColorError(ValueError):
    """Raised when a colour cannot be understood."""


THEMES: dict[str, list[Stop]] = {
    # Cool blue drifting through violet into a warm ember. The default.
    "dusk": [
        (0.00, (111, 143, 214)),
        (0.55, (155, 127, 212)),
        (0.82, (224, 162, 78)),
        (1.00, (209, 88, 79)),
    ],
    # Deliberately flat: no urgency signal, just a shape getting smaller.
    "mono": [
        (0.00, (215, 220, 227)),
        (1.00, (154, 161, 171)),
    ],
    "forest": [
        (0.00, (95, 164, 106)),
        (0.60, (201, 193, 78)),
        (1.00, (217, 139, 63)),
    ],
    "ember": [
        (0.00, (232, 176, 75)),
        (1.00, (200, 68, 47)),
    ],
}

DEFAULT_THEME = "dusk"

#: Foreground for hints, labels and other chrome.
CHROME = (108, 116, 130)


def parse_color(text: str) -> RGB:
    """Parse ``#rrggbb`` or ``#rgb`` (with or without the hash)."""
    match = _HEX.match(text.strip())
    if not match:
        raise ColorError(f"not a hex colour: {text!r}")
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(char * 2 for char in digits)
    return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))


def sample_theme(stops: list[Stop], elapsed: float) -> RGB:
    """Linearly interpolate ``stops`` at an elapsed fraction in ``[0, 1]``."""
    if not stops:
        raise ColorError("theme has no stops")
    position = min(1.0, max(0.0, elapsed))
    if position <= stops[0][0]:
        return stops[0][1]
    if position >= stops[-1][0]:
        return stops[-1][1]
    for (left_at, left), (right_at, right) in zip(stops, stops[1:]):
        if position <= right_at:
            span = right_at - left_at
            weight = 0.0 if span <= 0 else (position - left_at) / span
            return mix(left, right, weight)
    return stops[-1][1]


def mix(a: RGB, b: RGB, weight: float) -> RGB:
    """Blend ``a`` towards ``b``; ``weight`` of 0 keeps ``a``."""
    weight = min(1.0, max(0.0, weight))
    return (
        round(a[0] + (b[0] - a[0]) * weight),
        round(a[1] + (b[1] - a[1]) * weight),
        round(a[2] + (b[2] - a[2]) * weight),
    )


def scale(color: RGB, factor: float) -> RGB:
    """Multiply a colour's brightness, clamped to the byte range."""
    return (
        min(255, max(0, round(color[0] * factor))),
        min(255, max(0, round(color[1] * factor))),
        min(255, max(0, round(color[2] * factor))),
    )


def luminance(color: RGB) -> float:
    """Rough perceptual brightness in ``[0, 1]``."""
    red, green, blue = color
    return (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255.0
