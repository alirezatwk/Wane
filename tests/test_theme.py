import pytest

from wane.theme import (
    DEFAULT_THEME,
    THEMES,
    ColorError,
    luminance,
    mix,
    parse_color,
    sample_theme,
    scale,
)


@pytest.mark.parametrize(
    ("text", "rgb"),
    [
        ("#ff8800", (255, 136, 0)),
        ("ff8800", (255, 136, 0)),
        ("#f80", (255, 136, 0)),
        ("  #FFFFFF  ", (255, 255, 255)),
        ("000", (0, 0, 0)),
    ],
)
def test_parses_hex_colours(text, rgb):
    assert parse_color(text) == rgb


@pytest.mark.parametrize("text", ["", "#12345", "red", "#gggggg", "#12345678"])
def test_rejects_other_colours(text):
    with pytest.raises(ColorError):
        parse_color(text)


def test_every_theme_starts_and_ends_where_its_stops_do():
    for stops in THEMES.values():
        assert sample_theme(stops, 0.0) == stops[0][1]
        assert sample_theme(stops, 1.0) == stops[-1][1]


def test_every_theme_is_ordered_and_spans_the_whole_run():
    for name, stops in THEMES.items():
        positions = [position for position, _ in stops]
        assert positions == sorted(positions), name
        assert positions[0] == 0.0 and positions[-1] == 1.0, name


def test_sampling_interpolates_between_stops():
    stops = [(0.0, (0, 0, 0)), (1.0, (100, 200, 40))]
    assert sample_theme(stops, 0.5) == (50, 100, 20)


def test_sampling_clamps_out_of_range_positions():
    stops = [(0.0, (10, 10, 10)), (1.0, (90, 90, 90))]
    assert sample_theme(stops, -5.0) == (10, 10, 10)
    assert sample_theme(stops, 5.0) == (90, 90, 90)


def test_sampling_picks_the_right_segment_of_a_multi_stop_theme():
    stops = [(0.0, (0, 0, 0)), (0.5, (10, 10, 10)), (1.0, (110, 110, 110))]
    assert sample_theme(stops, 0.5) == (10, 10, 10)
    assert sample_theme(stops, 0.75) == (60, 60, 60)


def test_an_empty_theme_is_an_error():
    with pytest.raises(ColorError):
        sample_theme([], 0.5)


def test_the_default_theme_exists():
    assert DEFAULT_THEME in THEMES


@pytest.mark.parametrize("weight", [-1.0, 0.0, 0.5, 1.0, 2.0])
def test_mixing_stays_inside_the_endpoints(weight):
    result = mix((0, 0, 0), (100, 100, 100), weight)
    assert all(0 <= channel <= 100 for channel in result)


def test_scaling_clamps_to_the_byte_range():
    assert scale((100, 100, 100), 0.5) == (50, 50, 50)
    assert scale((200, 200, 200), 4.0) == (255, 255, 255)
    assert scale((200, 200, 200), -1.0) == (0, 0, 0)


def test_luminance_orders_black_grey_and_white():
    assert luminance((0, 0, 0)) == 0.0
    assert luminance((255, 255, 255)) == pytest.approx(1.0)
    assert 0.0 < luminance((128, 128, 128)) < 1.0
