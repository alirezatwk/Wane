"""A half-block pixel canvas.

Each terminal cell is split into two stacked pixels drawn with ``▀``: the
foreground colour paints the top half, the background colour the bottom one.
Since cells are roughly twice as tall as they are wide, the resulting pixels are
close to square, which is what lets a circle actually look like a circle.
"""

from __future__ import annotations

from .theme import RGB, mix

UPPER_HALF = "▀"
LOWER_HALF = "▄"
FULL_BLOCK = "█"

#: Rendering back-ends, in descending order of fidelity.
TRUECOLOR = "truecolor"
INDEXED = "256"
PLAIN = "none"

_RESET = "\x1b[0m"


class Canvas:
    """A ``cols`` x ``rows`` grid of cells, addressed as ``cols`` x ``2*rows`` pixels.

    A pixel left untouched is *transparent*: it renders as a plain space so the
    terminal's own background (including a translucent one) shows through.
    """

    def __init__(self, cols: int, rows: int, background: RGB = (0, 0, 0)) -> None:
        self.cols = max(0, cols)
        self.rows = max(0, rows)
        self.height = self.rows * 2
        self.background = background
        self._pixels: list[RGB | None] = [None] * (self.cols * self.height)
        self._text: dict[tuple[int, int], tuple[str, RGB]] = {}

    def clear(self) -> None:
        self._pixels = [None] * (self.cols * self.height)
        self._text.clear()

    def blend(self, x: int, y: int, color: RGB, alpha: float) -> None:
        """Composite ``color`` over pixel ``(x, y)`` with the given coverage."""
        if alpha <= 0.0 or not (0 <= x < self.cols and 0 <= y < self.height):
            return
        index = y * self.cols + x
        if alpha >= 1.0:
            blended = color
        else:
            under = self._pixels[index]
            blended = mix(self.background if under is None else under, color, alpha)
        self._pixels[index] = None if blended == self.background else blended

    def text(self, row: int, col: int, string: str, color: RGB) -> None:
        """Overlay a string of cells, clipped to the canvas."""
        if not (0 <= row < self.rows):
            return
        for offset, char in enumerate(string):
            column = col + offset
            if 0 <= column < self.cols:
                self._text[(row, column)] = (char, color)

    def centered_text(self, row: int, string: str, color: RGB) -> None:
        self.text(row, (self.cols - len(string)) // 2, string, color)

    def cell_backdrop(self, row: int, col: int) -> RGB | None:
        """The colour behind a cell, or ``None`` where nothing has been drawn."""
        if not (0 <= row < self.rows and 0 <= col < self.cols):
            return None
        top = self._pixels[(row * 2) * self.cols + col]
        bottom = self._pixels[(row * 2 + 1) * self.cols + col]
        return _cell_backdrop(top, bottom)

    def render(self, mode: str = TRUECOLOR) -> list[str]:
        """Render to one string per row.

        Each line assumes default colours on entry and resets before it ends, so
        lines can be concatenated or padded freely by the caller.
        """
        return [self._render_row(row, mode) for row in range(self.rows)]

    def _render_row(self, row: int, mode: str) -> str:
        top_base = (row * 2) * self.cols
        bottom_base = top_base + self.cols
        pixels = self._pixels
        parts: list[str] = []
        pen = _Pen(mode)
        for col in range(self.cols):
            overlay = self._text.get((row, col))
            top = pixels[top_base + col]
            bottom = pixels[bottom_base + col]
            if mode == PLAIN:
                # No background colour to work with, so the glyph alone has to
                # carry both halves — otherwise a solid disc reads as stripes.
                parts.append(overlay[0] if overlay else _plain_glyph(top, bottom))
                continue
            if overlay is not None:
                char, color = overlay
                parts.append(pen.paint(color, _cell_backdrop(top, bottom), char))
            elif top is None and bottom is None:
                parts.append(pen.paint(None, None, " "))
            elif top is not None and bottom is None:
                parts.append(pen.paint(top, None, UPPER_HALF))
            elif top is None:
                parts.append(pen.paint(bottom, None, LOWER_HALF))
            elif top == bottom:
                parts.append(pen.paint(top, None, FULL_BLOCK))
            else:
                parts.append(pen.paint(top, bottom, UPPER_HALF))
        parts.append(pen.close())
        return "".join(parts)


def _cell_backdrop(top: RGB | None, bottom: RGB | None) -> RGB | None:
    """The colour a text overlay should sit on, given the pixels beneath it."""
    if top is None:
        return bottom
    if bottom is None:
        return top
    return mix(top, bottom, 0.5)


def _plain_glyph(top: RGB | None, bottom: RGB | None) -> str:
    """The block that best stands in for two pixels when colour is unavailable."""
    if top is not None and bottom is not None:
        return FULL_BLOCK
    if top is not None:
        return UPPER_HALF
    if bottom is not None:
        return LOWER_HALF
    return " "


class _Pen:
    """Emits SGR sequences only when the colour actually changes."""

    def __init__(self, mode: str) -> None:
        self.mode = mode
        self._fg: RGB | None = None
        self._bg: RGB | None = None
        self._dirty = False

    def paint(self, fg: RGB | None, bg: RGB | None, char: str) -> str:
        codes = ""
        if fg != self._fg:
            codes += _sgr(fg, self.mode, background=False)
            self._fg = fg
        if bg != self._bg:
            codes += _sgr(bg, self.mode, background=True)
            self._bg = bg
        if codes:
            self._dirty = True
        return codes + char

    def close(self) -> str:
        return _RESET if self._dirty else ""


def _sgr(color: RGB | None, mode: str, *, background: bool) -> str:
    layer = 48 if background else 38
    if color is None:
        return f"\x1b[{layer + 1}m"  # 39 / 49: back to the terminal default
    if mode == INDEXED:
        return f"\x1b[{layer};5;{to_256(color)}m"
    red, green, blue = color
    return f"\x1b[{layer};2;{red};{green};{blue}m"


def to_256(color: RGB) -> int:
    """Approximate an RGB triple with an xterm-256 palette index."""
    red, green, blue = color
    if abs(red - green) < 10 and abs(green - blue) < 10 and abs(red - blue) < 10:
        gray = (red + green + blue) // 3
        if gray < 8:
            return 16
        if gray > 248:
            return 231
        return 232 + round((gray - 8) * 24 / 247)
    return 16 + 36 * _cube(red) + 6 * _cube(green) + _cube(blue)


def _cube(value: int) -> int:
    """Quantise a channel onto the 6-level colour cube."""
    return round(value * 5 / 255)
