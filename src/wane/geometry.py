"""Rasterisation of the timer face.

Instead of super-sampling, every edge of the shape is turned into an approximate
signed distance measured in pixels, and that distance becomes a coverage value.
One ``sqrt`` and one ``atan2`` per pixel buys a smoothly anti-aliased circle,
which matters at these resolutions — a face is rarely more than 40 pixels wide.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .canvas import Canvas
from .theme import RGB, scale

TAU = math.tau

WEDGE = "wedge"
SHRINK = "shrink"
RING = "ring"
STYLES = (WEDGE, SHRINK, RING)

CLOCKWISE = "cw"
COUNTERCLOCKWISE = "ccw"
DIRECTIONS = (CLOCKWISE, COUNTERCLOCKWISE)

#: Ring thickness, as a fraction of the outer radius.
RING_THICKNESS = 0.24

#: How much darker the rim is than the centre. Flat by default: a radial
#: gradient gives every pixel its own colour, which defeats the renderer's
#: run-batching and roughly triples the bytes a frame costs — a poor trade for
#: an effect you can barely see at this size. Raise it if you want the depth.
RIM_FALLOFF = 0.0


@dataclass(frozen=True)
class Face:
    """Where the face sits, in canvas pixel coordinates."""

    cx: float
    cy: float
    rx: float
    ry: float

    @classmethod
    def fit(
        cls,
        left: float,
        top: float,
        right: float,
        bottom: float,
        *,
        size: float = 0.86,
        aspect: float = 1.0,
    ) -> Face:
        """The largest face of relative ``size`` that fits in a pixel box.

        ``aspect`` stretches the face horizontally to compensate for terminals
        whose cells are not exactly twice as tall as they are wide.
        """
        radius = size * min((right - left) / 2.0 / max(aspect, 1e-6), (bottom - top) / 2.0)
        radius = max(radius, 0.0)
        return cls(
            cx=(left + right) / 2.0,
            cy=(top + bottom) / 2.0,
            rx=max(radius * aspect, 1e-6),
            ry=max(radius, 1e-6),
        )


def sample(
    face: Face,
    fraction: float,
    style: str,
    direction: str,
    px: float,
    py: float,
) -> tuple[float, float]:
    """Sample the face at a pixel centre.

    Returns ``(coverage, depth)``: how much of the pixel the shape covers, in
    ``[0, 1]``, and how far out the pixel sits between centre (0) and rim (1).
    """
    outer = fraction if style == SHRINK else 1.0
    if fraction <= 0.0 or outer <= 0.0:
        return 0.0, 0.0

    u = (px - face.cx) / face.rx
    v = (py - face.cy) / face.ry
    distance = math.hypot(u, v)
    if distance < 1e-9:
        # |grad| is undefined at the centre; any pixel-scale value will do.
        slope = 1.0 / min(face.rx, face.ry)
    else:
        slope = math.hypot(u / face.rx, v / face.ry) / distance

    coverage = _edge((outer - distance) / slope)
    if coverage <= 0.0:
        return 0.0, min(1.0, distance / outer)

    if style == RING:
        inner = outer * (1.0 - RING_THICKNESS)
        coverage *= _edge((distance - inner) / slope)

    if style in (WEDGE, RING) and fraction < 1.0:
        coverage *= _sector(face, u, v, fraction, direction)

    return max(0.0, min(1.0, coverage)), min(1.0, distance / outer)


def _edge(signed_pixels: float) -> float:
    """Coverage of a pixel straddling an edge ``signed_pixels`` away."""
    return min(1.0, max(0.0, signed_pixels + 0.5))


def _sector(face: Face, u: float, v: float, fraction: float, direction: str) -> float:
    """Coverage from the two straight edges of the remaining wedge.

    One edge is pinned at twelve o'clock and the other sweeps around, so the
    gap opens from the top and widens like a hand going round. Measuring the
    angle *anti*-clockwise makes that free edge travel clockwise, which is the
    familiar direction; ``ccw`` measures the other way to reverse it.
    """
    theta = math.atan2(-u, -v) if direction == CLOCKWISE else math.atan2(u, -v)
    theta %= TAU

    span = fraction * TAU
    radius_px = math.hypot(u * face.rx, v * face.ry)
    reach = min(theta, span - theta) * radius_px
    if radius_px < 1.0:
        # Within a pixel of the apex the angle is meaningless; fade towards the
        # share of directions the wedge actually covers.
        return _edge(reach) * radius_px + fraction * (1.0 - radius_px)
    return _edge(reach)


def draw_face(
    canvas: Canvas,
    face: Face,
    fraction: float,
    style: str,
    direction: str,
    color: RGB,
    *,
    intensity: float = 1.0,
    rim_falloff: float = RIM_FALLOFF,
) -> None:
    """Composite the face onto ``canvas``."""
    if fraction <= 0.0 or intensity <= 0.0:
        return
    outer = fraction if style == SHRINK else 1.0

    x0 = max(0, int(math.floor(face.cx - face.rx * outer)) - 1)
    x1 = min(canvas.cols, int(math.ceil(face.cx + face.rx * outer)) + 2)
    y0 = max(0, int(math.floor(face.cy - face.ry * outer)) - 1)
    y1 = min(canvas.height, int(math.ceil(face.cy + face.ry * outer)) + 2)

    shaded = rim_falloff > 0.0
    for y in range(y0, y1):
        py = y + 0.5
        for x in range(x0, x1):
            coverage, depth = sample(face, fraction, style, direction, x + 0.5, py)
            if coverage <= 0.001:
                continue
            ink = scale(color, 1.0 - rim_falloff * depth) if shaded else color
            canvas.blend(x, y, ink, coverage * intensity)
