"""Command line entry point."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .app import Options, run
from .duration import DurationError, parse_duration
from .geometry import DIRECTIONS, STYLES
from .terminal import TerminalError
from .theme import DEFAULT_THEME, THEMES, ColorError, parse_color

EPILOG = """\
examples:
  wane                     a twenty-five minute circle
  wane 8m --bell           eight minutes, then a beep
  wane 1h30m -s ring       an hour and a half, drawn as an arc
  wane 45m -l draft        labelled, for when several are open
  wane 5m -x --exec 'mpv chime.ogg'   run something and get out of the way

keys:
  space / p   pause or resume        d   show or hide the remaining time
  r           back to a full circle  s   cycle through the styles
  + / -       add or drop a minute   q   quit
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wane",
        description="A countdown timer that starts as a full circle and wanes to nothing.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "duration",
        nargs="?",
        default="25m",
        help="how long, e.g. 90s, 25m, 1h30m, 25:00 (default: %(default)s)",
    )

    look = parser.add_argument_group("appearance")
    look.add_argument("-s", "--style", choices=STYLES, default=STYLES[0], help="how the circle empties")
    look.add_argument("-t", "--theme", choices=sorted(THEMES), default=DEFAULT_THEME)
    look.add_argument("-c", "--color", metavar="HEX", help="one fixed colour instead of a theme")
    look.add_argument("-l", "--label", metavar="TEXT", help="a caption above the circle")
    look.add_argument("-d", "--digits", action="store_true", help="also show the time remaining")
    look.add_argument(
        "--direction", choices=DIRECTIONS, default=DIRECTIONS[0], help="which way the edge sweeps"
    )
    look.add_argument("--size", type=float, default=0.86, metavar="F", help="share of the window to fill")
    look.add_argument(
        "--aspect", type=float, default=1.0, metavar="F", help="widen the circle if your cells are narrow"
    )
    look.add_argument(
        "--bg",
        metavar="HEX",
        default="auto",
        help="background to blend against (default: ask the terminal)",
    )
    look.add_argument("--color-mode", choices=("auto", "truecolor", "256", "none"), default="auto")
    look.add_argument("--no-hints", action="store_true", help="never show the key hints")
    look.add_argument(
        "--fps", type=float, default=10.0, metavar="N", help="redraw ceiling (default: %(default)s)"
    )

    finish = parser.add_argument_group("when the time is up")
    finish.add_argument("-b", "--bell", action="store_true", help="ring the terminal bell")
    finish.add_argument("-n", "--notify", action="store_true", help="post a desktop notification")
    finish.add_argument("--exec", dest="command", metavar="CMD", help="run a shell command")
    finish.add_argument("-x", "--exit-on-finish", action="store_true", help="exit instead of waiting")

    parser.add_argument("-V", "--version", action="version", version=f"wane {__version__}")
    return parser


def to_options(args: argparse.Namespace) -> Options:
    """Turn parsed arguments into validated :class:`Options`."""
    duration = parse_duration(args.duration)

    if not 0.05 <= args.size <= 1.0:
        raise ValueError("--size must be between 0.05 and 1.0")
    if not 0.2 <= args.aspect <= 5.0:
        raise ValueError("--aspect must be between 0.2 and 5.0")
    if not 1.0 <= args.fps <= 60.0:
        raise ValueError("--fps must be between 1 and 60")

    background = None if args.bg == "auto" else parse_color(args.bg)
    color = parse_color(args.color) if args.color else None

    return Options(
        duration=duration,
        style=args.style,
        direction=args.direction,
        theme=THEMES[args.theme],
        color=color,
        size=args.size,
        aspect=args.aspect,
        fps=args.fps,
        digits=args.digits,
        label=args.label,
        hints=not args.no_hints,
        bell=args.bell,
        desktop=args.notify,
        command=args.command,
        exit_on_finish=args.exit_on_finish,
        background=background,
        color_mode=args.color_mode,
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        options = to_options(args)
    except (DurationError, ColorError, ValueError) as error:
        parser.error(str(error))
        return 2  # unreachable; argparse exits

    if not _can_draw_blocks():
        print(
            "wane: this terminal cannot print block characters. Try a UTF-8 locale, "
            "e.g. LC_ALL=C.UTF-8 wane",
            file=sys.stderr,
        )
        return 1

    try:
        return run(options)
    except TerminalError as error:
        print(f"wane: {error}", file=sys.stderr)
        return 1


def _can_draw_blocks() -> bool:
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        "▀▄█·".encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return False
    return True


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
