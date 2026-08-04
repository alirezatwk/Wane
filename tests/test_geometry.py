import math

import pytest

from wane.canvas import Canvas
from wane.geometry import RING, SHRINK, WEDGE, Face, draw_face, sample

FACE = Face(cx=20.0, cy=20.0, rx=10.0, ry=10.0)

UP = (20.0, 12.0)
DOWN = (20.0, 28.0)
LEFT = (12.0, 20.0)
RIGHT = (28.0, 20.0)
UPPER_LEFT = (15.0, 15.0)
UPPER_RIGHT = (25.0, 15.0)


def coverage(fraction, style, direction, point):
    return sample(FACE, fraction, style, direction, *point)[0]


def total_ink(fraction, style=WEDGE, direction="cw"):
    """Summed coverage over a grid enclosing the face — i.e. its area in pixels."""
    return sum(
        sample(FACE, fraction, style, direction, x + 0.5, y + 0.5)[0] for y in range(40) for x in range(40)
    )


def test_fit_centres_the_face_and_respects_size():
    face = Face.fit(0.0, 0.0, 40.0, 20.0, size=0.5)
    assert (face.cx, face.cy) == (20.0, 10.0)
    assert face.rx == pytest.approx(5.0)  # half of the smaller half-extent
    assert face.ry == pytest.approx(5.0)


def test_fit_stretches_horizontally_for_narrow_cells():
    face = Face.fit(0.0, 0.0, 100.0, 100.0, size=1.0, aspect=2.0)
    assert face.rx == pytest.approx(2.0 * face.ry)


def test_full_circle_is_solid_inside_and_empty_outside():
    for point in (UP, DOWN, LEFT, RIGHT, (20.0, 20.0)):
        assert coverage(1.0, WEDGE, "cw", point) == pytest.approx(1.0)
    assert coverage(1.0, WEDGE, "cw", (20.0, 2.0)) == 0.0


def test_nothing_is_drawn_at_zero():
    for style in (WEDGE, SHRINK, RING):
        assert coverage(0.0, style, "cw", (20.0, 20.0)) == 0.0


def test_edges_are_antialiased_rather_than_hard():
    """A pixel straddling the rim is partly covered, not simply on or off."""
    partial = coverage(1.0, WEDGE, "cw", (FACE.cx + FACE.rx, FACE.cy))
    assert 0.2 < partial < 0.8


def test_clockwise_sweep_empties_the_top_right_first():
    # 30% left: the gap has swept 70% of the way round, starting from twelve.
    assert coverage(0.3, WEDGE, "cw", UPPER_LEFT) == pytest.approx(1.0)
    assert coverage(0.3, WEDGE, "cw", LEFT) == pytest.approx(1.0)
    assert coverage(0.3, WEDGE, "cw", UPPER_RIGHT) == 0.0
    assert coverage(0.3, WEDGE, "cw", RIGHT) == 0.0
    assert coverage(0.3, WEDGE, "cw", DOWN) == 0.0


def test_counterclockwise_mirrors_it():
    assert coverage(0.3, WEDGE, "ccw", UPPER_RIGHT) == pytest.approx(1.0)
    assert coverage(0.3, WEDGE, "ccw", RIGHT) == pytest.approx(1.0)
    assert coverage(0.3, WEDGE, "ccw", UPPER_LEFT) == 0.0
    assert coverage(0.3, WEDGE, "ccw", LEFT) == 0.0


def test_the_pinned_edge_sits_at_twelve_oclock():
    """Straight up is the seam, so it is half covered whenever a gap exists."""
    assert coverage(0.5, WEDGE, "cw", UP) == pytest.approx(0.5, abs=0.05)


def test_shrink_pulls_the_rim_inwards():
    halfway = (FACE.cx + 0.5 * FACE.rx, FACE.cy)
    quarter = (FACE.cx + 0.25 * FACE.rx, FACE.cy)
    assert coverage(0.7, SHRINK, "cw", halfway) == pytest.approx(1.0)
    assert coverage(0.3, SHRINK, "cw", halfway) == 0.0
    assert coverage(0.3, SHRINK, "cw", quarter) == pytest.approx(1.0)


def test_ring_is_hollow():
    assert coverage(1.0, RING, "cw", (FACE.cx, FACE.cy)) == 0.0
    assert coverage(1.0, RING, "cw", (FACE.cx + 0.95 * FACE.rx, FACE.cy)) == pytest.approx(1.0)


@pytest.mark.parametrize("style", [WEDGE, SHRINK, RING])
def test_ink_only_ever_decreases(style):
    amounts = [total_ink(fraction, style) for fraction in (1.0, 0.75, 0.5, 0.25, 0.05)]
    assert amounts == sorted(amounts, reverse=True)
    assert amounts[0] > 0


def test_a_full_wedge_covers_the_whole_disc():
    assert total_ink(1.0) == pytest.approx(math.pi * FACE.rx * FACE.ry, rel=0.03)


def test_wedge_area_tracks_the_time_left():
    """Half the time remaining should paint about half the disc."""
    assert total_ink(0.5) == pytest.approx(total_ink(1.0) / 2, rel=0.05)


def test_shrink_area_falls_off_with_the_square_of_the_radius():
    assert total_ink(0.5, SHRINK) == pytest.approx(total_ink(1.0, SHRINK) / 4, rel=0.06)


def test_draw_face_stays_inside_the_canvas():
    canvas = Canvas(8, 4)
    face = Face(cx=4.0, cy=4.0, rx=50.0, ry=50.0)  # far larger than the canvas
    draw_face(canvas, face, 1.0, WEDGE, "cw", (200, 200, 200))
    assert all(char != " " for line in canvas.render("none") for char in line)


def test_sample_reports_depth_from_centre_to_rim():
    assert sample(FACE, 1.0, WEDGE, "cw", FACE.cx, FACE.cy)[1] == pytest.approx(0.0)
    assert sample(FACE, 1.0, WEDGE, "cw", FACE.cx + FACE.rx, FACE.cy)[1] == pytest.approx(1.0)


def test_apex_fades_instead_of_snapping():
    """The pixel at the centre has no meaningful angle, so it fades instead."""
    values = [sample(FACE, f, WEDGE, "cw", FACE.cx, FACE.cy)[0] for f in (0.2, 0.5, 0.9)]
    assert values == sorted(values)
    assert 0.0 < values[0] < values[-1] <= 1.0


def test_coverage_falls_monotonically_through_the_rim():
    walk = [
        sample(FACE, 1.0, WEDGE, "cw", FACE.cx + FACE.rx * step / 10.0, FACE.cy)[0] for step in range(6, 15)
    ]
    assert walk == sorted(walk, reverse=True)
    assert walk[0] == pytest.approx(1.0)
    assert walk[-1] == pytest.approx(0.0)


def test_intensity_scales_the_whole_face():
    dim, bright = Canvas(40, 20), Canvas(40, 20)
    draw_face(dim, FACE, 1.0, WEDGE, "cw", (200, 200, 200), intensity=0.5)
    draw_face(bright, FACE, 1.0, WEDGE, "cw", (200, 200, 200), intensity=1.0)
    centre = (int(FACE.cy) // 2, int(FACE.cx))
    assert dim.cell_backdrop(*centre) < bright.cell_backdrop(*centre)
