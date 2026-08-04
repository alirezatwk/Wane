import pytest

from wane.duration import DurationError, format_duration, parse_duration


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("90s", 90),
        ("25m", 1500),
        ("2h", 7200),
        ("1h30m", 5400),
        ("1h30", 5400),  # a bare number inherits the next smaller unit
        ("1m30", 90),
        ("25", 1500),  # a lone number is minutes
        ("0.5m", 30),
        ("1 h 30 m", 5400),
        ("2 minutes", 120),
        ("45 SECONDS", 45),
        ("25:00", 1500),
        ("1:30", 90),
        ("1:30:00", 5400),
        ("0:05", 5),
    ],
)
def test_parses(text, seconds):
    assert parse_duration(text) == pytest.approx(seconds)


def test_bare_number_chains_down_two_units():
    assert parse_duration("1h30m20") == 5420


@pytest.mark.parametrize("text", ["", "   ", "banana", "5x", "-5m", "0", "0s", "30s10", "200h"])
def test_rejects(text):
    with pytest.raises(DurationError):
        parse_duration(text)


@pytest.mark.parametrize(
    ("seconds", "shown"),
    [
        (1500, "25:00"),
        (0, "0:00"),
        (0.2, "0:01"),  # rounds up, so 0:00 means genuinely spent
        (59.9, "1:00"),
        (60, "1:00"),
        (5400, "1:30:00"),
        (3599, "59:59"),
        (-3, "0:00"),
    ],
)
def test_formats(seconds, shown):
    assert format_duration(seconds) == shown
