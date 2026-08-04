import re

import pytest

from wane.canvas import FULL_BLOCK, INDEXED, LOWER_HALF, PLAIN, TRUECOLOR, UPPER_HALF, Canvas, to_256

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def visible(line):
    return ANSI.sub("", line)


def test_an_untouched_canvas_is_blank_and_uncoloured():
    canvas = Canvas(4, 2)
    assert canvas.render(TRUECOLOR) == ["    ", "    "]


def test_both_halves_of_a_cell_become_one_full_block():
    canvas = Canvas(1, 1)
    canvas.blend(0, 0, (10, 20, 30), 1.0)
    canvas.blend(0, 1, (10, 20, 30), 1.0)
    assert visible(canvas.render(TRUECOLOR)[0]) == FULL_BLOCK


def test_half_filled_cells_pick_the_matching_glyph():
    top_only, bottom_only = Canvas(1, 1), Canvas(1, 1)
    top_only.blend(0, 0, (10, 20, 30), 1.0)
    bottom_only.blend(0, 1, (10, 20, 30), 1.0)
    assert visible(top_only.render(TRUECOLOR)[0]) == UPPER_HALF
    assert visible(bottom_only.render(TRUECOLOR)[0]) == LOWER_HALF


def test_differing_halves_use_foreground_and_background():
    canvas = Canvas(1, 1)
    canvas.blend(0, 0, (255, 0, 0), 1.0)
    canvas.blend(0, 1, (0, 0, 255), 1.0)
    line = canvas.render(TRUECOLOR)[0]
    assert "\x1b[38;2;255;0;0m" in line
    assert "\x1b[48;2;0;0;255m" in line
    assert visible(line) == UPPER_HALF


def test_partial_coverage_blends_towards_the_background():
    canvas = Canvas(1, 1, background=(0, 0, 0))
    canvas.blend(0, 0, (200, 200, 200), 0.5)
    assert "\x1b[38;2;100;100;100m" in canvas.render(TRUECOLOR)[0]


def test_pixels_matching_the_background_stay_transparent():
    """So a translucent terminal keeps showing through the empty area."""
    canvas = Canvas(1, 1, background=(20, 20, 20))
    canvas.blend(0, 0, (20, 20, 20), 1.0)
    assert canvas.render(TRUECOLOR)[0] == " "


def test_blending_accumulates_on_the_same_pixel():
    canvas = Canvas(1, 1, background=(0, 0, 0))
    canvas.blend(0, 0, (100, 100, 100), 1.0)
    canvas.blend(0, 0, (200, 200, 200), 0.5)
    assert "\x1b[38;2;150;150;150m" in canvas.render(TRUECOLOR)[0]


def test_drawing_outside_the_canvas_is_ignored():
    canvas = Canvas(2, 1)
    for x, y in [(-1, 0), (2, 0), (0, -1), (0, 2), (99, 99)]:
        canvas.blend(x, y, (255, 255, 255), 1.0)
    assert canvas.render(TRUECOLOR) == ["  "]


def test_colour_codes_are_only_emitted_when_they_change():
    canvas = Canvas(6, 1)
    for x in range(6):
        canvas.blend(x, 0, (7, 8, 9), 1.0)
    line = canvas.render(TRUECOLOR)[0]
    assert line.count("\x1b[38;2;7;8;9m") == 1


def test_every_line_resets_what_it_set():
    canvas = Canvas(2, 1)
    canvas.blend(0, 0, (1, 2, 3), 1.0)
    assert canvas.render(TRUECOLOR)[0].endswith("\x1b[0m")


def test_indexed_mode_uses_palette_escapes():
    canvas = Canvas(1, 1)
    canvas.blend(0, 0, (255, 0, 0), 1.0)
    line = canvas.render(INDEXED)[0]
    assert "\x1b[38;5;196m" in line
    assert "38;2;" not in line


def test_plain_mode_emits_no_escapes_at_all():
    canvas = Canvas(2, 1)
    canvas.blend(0, 0, (255, 0, 0), 1.0)
    canvas.blend(0, 1, (255, 0, 0), 1.0)
    line = canvas.render(PLAIN)[0]
    assert "\x1b" not in line
    assert line == FULL_BLOCK + " "


def test_text_is_overlaid_on_top_of_pixels():
    canvas = Canvas(5, 1)
    for x in range(5):
        canvas.blend(x, 0, (90, 90, 90), 1.0)
        canvas.blend(x, 1, (90, 90, 90), 1.0)
    canvas.text(0, 1, "hi", (250, 250, 250))
    assert visible(canvas.render(TRUECOLOR)[0]) == FULL_BLOCK + "hi" + FULL_BLOCK * 2


def test_text_is_clipped_rather_than_wrapped():
    canvas = Canvas(3, 1)
    canvas.text(0, 2, "abc", (1, 1, 1))
    canvas.text(5, 0, "off", (1, 1, 1))
    assert visible(canvas.render(TRUECOLOR)[0]) == "  a"


def test_centered_text_is_centred():
    canvas = Canvas(9, 1)
    canvas.centered_text(0, "abc", (1, 1, 1))
    assert visible(canvas.render(TRUECOLOR)[0]) == "   abc   "


def test_cell_backdrop_reports_what_lies_beneath():
    canvas = Canvas(2, 1)
    canvas.blend(0, 0, (0, 0, 100), 1.0)
    canvas.blend(0, 1, (0, 0, 200), 1.0)
    assert canvas.cell_backdrop(0, 0) == (0, 0, 150)  # the mean of the two halves
    assert canvas.cell_backdrop(0, 1) is None
    assert canvas.cell_backdrop(9, 9) is None


def test_clear_empties_pixels_and_text():
    canvas = Canvas(2, 1)
    canvas.blend(0, 0, (5, 5, 5), 1.0)
    canvas.text(0, 0, "x", (1, 1, 1))
    canvas.clear()
    assert canvas.render(TRUECOLOR) == ["  "]


@pytest.mark.parametrize(
    ("color", "index"),
    [
        ((0, 0, 0), 16),
        ((255, 255, 255), 231),
        ((128, 128, 128), 244),
        ((255, 0, 0), 196),
        ((0, 255, 0), 46),
    ],
)
def test_256_colour_approximation(color, index):
    assert to_256(color) == index
