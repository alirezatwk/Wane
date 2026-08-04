"""POSIX terminal plumbing: raw-ish input, the alternate screen, resize events."""

from __future__ import annotations

import contextlib
import os
import re
import select
import signal
import sys
import termios
import tty
from types import FrameType, TracebackType

from .theme import RGB

ENTER_ALT_SCREEN = "\x1b[?1049h"
LEAVE_ALT_SCREEN = "\x1b[?1049l"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
CLEAR = "\x1b[2J"
HOME = "\x1b[H"

_OSC11_QUERY = "\x1b]11;?\x07"
_OSC11_REPLY = re.compile(rb"\x1b\]11;rgb:([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})")


class TerminalError(RuntimeError):
    """Raised when stdin/stdout is not a terminal we can drive."""


class Terminal:
    """Puts the terminal into a drawable state and reliably puts it back."""

    def __init__(self) -> None:
        if not sys.stdout.isatty():
            raise TerminalError("stdout is not a terminal")
        if not sys.stdin.isatty():
            raise TerminalError("stdin is not a terminal")
        self._out = sys.stdout
        self._fd = sys.stdin.fileno()
        self._saved: list | None = None
        self._handlers: dict[int, object] = {}
        self.resized = False

    # -- lifecycle ---------------------------------------------------------

    def __enter__(self) -> Terminal:
        self._saved = termios.tcgetattr(self._fd)
        # cbreak rather than raw: ISIG survives, so Ctrl-C still signals and
        # OPOST still turns "\n" into a proper CRLF.
        tty.setcbreak(self._fd, termios.TCSANOW)
        self._install(signal.SIGWINCH, self._on_resize)
        # Without these, a `kill` would skip __exit__ and leave the caller's
        # shell in cbreak mode on the alternate screen.
        for signum in (signal.SIGTERM, signal.SIGHUP):
            self._install(signum, self._on_terminate)
        self.write(ENTER_ALT_SCREEN + HIDE_CURSOR + CLEAR)
        self.flush()
        return self

    def _install(self, signum: int, handler) -> None:
        try:
            self._handlers[signum] = signal.getsignal(signum)
            signal.signal(signum, handler)
        except (OSError, ValueError):  # pragma: no cover - not the main thread
            self._handlers.pop(signum, None)

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.write(SHOW_CURSOR + LEAVE_ALT_SCREEN + "\x1b[0m")
        self.flush()
        for signum, handler in self._handlers.items():
            if handler is not None:
                signal.signal(signum, handler)
        self._handlers.clear()
        if self._saved is not None:
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._saved)
            self._saved = None

    def _on_resize(self, signum: int, frame: FrameType | None) -> None:
        self.resized = True

    def _on_terminate(self, signum: int, frame: FrameType | None) -> None:
        # Raising unwinds through __exit__, which puts the terminal back.
        raise SystemExit(128 + signum)

    # -- output ------------------------------------------------------------

    def write(self, text: str) -> None:
        self._out.write(text)

    def flush(self) -> None:
        with contextlib.suppress(BrokenPipeError):  # the terminal may have gone away
            self._out.flush()

    def size(self) -> tuple[int, int]:
        """Terminal size as ``(columns, rows)``."""
        try:
            columns, rows = os.get_terminal_size(self._out.fileno())
        except OSError:  # pragma: no cover - detached terminal
            columns, rows = 80, 24
        return max(1, columns), max(1, rows)

    # -- input -------------------------------------------------------------

    def read(self, timeout: float) -> bytes:
        """Wait up to ``timeout`` seconds for input; may return ``b""``."""
        try:
            ready, _, _ = select.select([self._fd], [], [], max(0.0, timeout))
        except (InterruptedError, OSError):  # pragma: no cover - signal race
            return b""
        if not ready:
            return b""
        try:
            return os.read(self._fd, 1024)
        except (BlockingIOError, InterruptedError, OSError):  # pragma: no cover
            return b""

    def background_color(self, timeout: float = 0.12) -> RGB | None:
        """Ask the terminal for its background colour via OSC 11.

        Anti-aliasing has to blend towards *something*; knowing the real
        background is the difference between soft edges and a grey halo on a
        light theme. Terminals that stay quiet simply get the fallback.
        """
        self.write(_OSC11_QUERY)
        self.flush()
        buffer = b""
        for _ in range(4):
            chunk = self.read(timeout)
            if not chunk:
                break
            buffer += chunk
            color = parse_background_reply(buffer)
            if color is not None:
                return color
        return None


def parse_background_reply(data: bytes) -> RGB | None:
    """Pull an RGB triple out of a terminal's OSC 11 answer."""
    match = _OSC11_REPLY.search(data)
    if match is None:
        return None
    return (_scale_hex(match.group(1)), _scale_hex(match.group(2)), _scale_hex(match.group(3)))


def _scale_hex(component: bytes) -> int:
    """Normalise a 1-to-4 digit hex component to 0-255."""
    digits = component.decode("ascii")
    maximum = (1 << (4 * len(digits))) - 1
    return round(int(digits, 16) * 255 / maximum)


def decode_keys(data: bytes) -> list[str]:
    """Turn raw input bytes into simple key names.

    Escape sequences (arrows, mouse reports, terminal replies) are swallowed;
    only a lone ESC counts as a keypress.
    """
    text = data.decode("utf-8", "replace")
    keys: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char != "\x1b":
            keys.append(char)
            index += 1
            continue
        if index + 1 >= len(text):
            keys.append("esc")
            break
        if text[index + 1] in "[O":
            cursor = index + 2
            while cursor < len(text) and not ("@" <= text[cursor] <= "~"):
                cursor += 1
            index = cursor + 1
        elif text[index + 1] == "]":
            cursor = index + 2
            while cursor < len(text) and text[cursor] not in "\x07\x1b":
                cursor += 1
            index = cursor + 1
        else:
            index += 2  # Alt-modified key; nothing here binds one
    return keys
