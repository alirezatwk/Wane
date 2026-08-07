import pytest

from wane.cli import build_parser, main, to_options
from wane.duration import DurationError
from wane.theme import THEMES, ColorError


def options_for(*argv):
    return to_options(build_parser().parse_args(list(argv)))


def test_the_default_is_a_twenty_five_minute_circle():
    options = options_for()
    assert options.duration == 1500
    assert options.style == "wedge"
    assert options.direction == "cw"
    assert options.theme is THEMES["dusk"]
    assert options.hints is True
    assert options.digits is False
    assert options.background is None  # ask the terminal


def test_duration_is_parsed_from_the_positional_argument():
    assert options_for("1h30m").duration == 5400


@pytest.mark.parametrize("bad", ["banana", "0", "-5m"])
def test_a_bad_duration_is_refused(bad):
    with pytest.raises(DurationError):
        # ``--`` keeps a leading minus sign from being interpreted as an option,
        # allowing this unit test to exercise duration validation consistently.
        options_for("--", bad)


def test_appearance_flags_are_carried_through():
    options = options_for(
        "5m", "-s", "ring", "-t", "ember", "-l", "draft", "-d", "--direction", "ccw", "--no-hints"
    )
    assert options.style == "ring"
    assert options.theme is THEMES["ember"]
    assert options.label == "draft"
    assert options.digits is True
    assert options.direction == "ccw"
    assert options.hints is False


def test_an_explicit_colour_overrides_the_theme():
    assert options_for("-c", "#ff8800").color == (255, 136, 0)
    assert options_for().color is None


def test_a_bad_colour_is_refused():
    with pytest.raises(ColorError):
        options_for("-c", "chartreuse")


def test_an_explicit_background_skips_the_terminal_query():
    assert options_for("--bg", "#101010").background == (16, 16, 16)


def test_finish_actions_are_carried_through():
    options = options_for("5m", "-b", "-n", "-x", "--exec", "echo done")
    assert options.bell is True
    assert options.desktop is True
    assert options.exit_on_finish is True
    assert options.command == "echo done"


@pytest.mark.parametrize(
    "argv",
    [
        ("--size", "0"),
        ("--size", "1.5"),
        ("--aspect", "0"),
        ("--aspect", "9"),
        ("--fps", "0"),
        ("--fps", "500"),
    ],
)
def test_out_of_range_numbers_are_refused(argv):
    with pytest.raises(ValueError):
        options_for(*argv)


def test_in_range_numbers_are_accepted():
    options = options_for("--size", "0.5", "--aspect", "1.8", "--fps", "24")
    assert (options.size, options.aspect, options.fps) == (0.5, 1.8, 24.0)


def test_version_exits_cleanly(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert "wane" in capsys.readouterr().out


def test_a_bad_argument_exits_with_usage(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["nonsense"])
    assert exit_info.value.code == 2
    assert "usage" in capsys.readouterr().err


def test_running_without_a_terminal_fails_politely(capsys):
    """pytest captures stdout, so this exercises the piped case."""
    assert main(["1m"]) == 1
    assert "not a terminal" in capsys.readouterr().err
