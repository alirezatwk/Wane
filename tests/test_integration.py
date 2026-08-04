"""End-to-end runs against a real pseudo-terminal.

These are the only tests that exercise raw mode, the alternate screen and the
restore path — the parts most likely to leave someone's terminal in a mess.
"""

import os
import select
import struct
import subprocess
import sys
import time

import pytest

pty = pytest.importorskip("pty")
termios = pytest.importorskip("termios")
fcntl = pytest.importorskip("fcntl")

pytestmark = pytest.mark.slow

ALT_SCREEN_ON = "\x1b[?1049h"
ALT_SCREEN_OFF = "\x1b[?1049l"
SHOW_CURSOR = "\x1b[?25h"


def _take_controlling_terminal():  # pragma: no cover - runs in the child
    """Make the pty this process's controlling terminal.

    Without it the line discipline has no foreground process group to signal,
    so Ctrl-C would be silently swallowed instead of raising SIGINT.
    """
    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


def drive(args, keys=b"", press_after=0.6, timeout=20.0, size=(20, 60), signal_after=None):
    """Run wane on a pty, optionally send keys, and return (exit code, output)."""
    controller, follower = pty.openpty()
    fcntl.ioctl(follower, termios.TIOCSWINSZ, struct.pack("HHHH", size[0], size[1], 0, 0))
    process = subprocess.Popen(
        [sys.executable, "-m", "wane", *args],
        stdin=follower,
        stdout=follower,
        stderr=follower,
        close_fds=True,
        preexec_fn=_take_controlling_terminal,  # noqa: PLW1509 - single-threaded test
    )
    os.close(follower)

    output = b""
    started = time.monotonic()
    pressed = not keys
    signalled = signal_after is None
    try:
        while time.monotonic() - started < timeout:
            ready, _, _ = select.select([controller], [], [], 0.05)
            if ready:
                try:
                    chunk = os.read(controller, 65536)
                except OSError:  # the follower side closed
                    break
                if not chunk:
                    break
                output += chunk
            if not pressed and time.monotonic() - started > press_after:
                os.write(controller, keys)
                pressed = True
            if not signalled and time.monotonic() - started > press_after:
                process.send_signal(signal_after)
                signalled = True
            if process.poll() is not None and not ready:
                break
        else:
            process.kill()
            pytest.fail(f"wane {args} did not exit within {timeout}s")
        return process.wait(timeout=5), output.decode("utf-8", "replace")
    finally:
        if process.poll() is None:  # pragma: no cover - only on failure
            process.kill()
            process.wait(timeout=5)
        os.close(controller)


def test_it_draws_a_circle_and_quits_on_q():
    code, output = drive(["30m", "-l", "planning"], keys=b"q")
    assert code == 0
    assert any(glyph in output for glyph in "▀▄█")
    assert "planning" in output


def test_it_leaves_the_terminal_as_it_found_it():
    _, output = drive(["30m"], keys=b"q")
    assert output.index(ALT_SCREEN_ON) < output.index(ALT_SCREEN_OFF)
    assert output.rindex(SHOW_CURSOR) > output.rindex(ALT_SCREEN_ON)


def test_it_asks_the_terminal_for_its_background_and_survives_the_silence():
    _, output = drive(["30m"], keys=b"q")
    assert "\x1b]11;?" in output


def test_a_long_timer_barely_redraws():
    """Nothing visible changes for seconds at a time, so nothing should be sent."""
    _, output = drive(["45m", "--no-hints"], keys=b"q", press_after=2.5)
    assert output.count("\x1b[H") <= 2


def test_it_exits_by_itself_when_asked_to():
    code, _ = drive(["1s", "-x"], timeout=20.0)
    assert code == 0


def test_it_waits_to_be_dismissed_once_the_time_is_up():
    code, output = drive(["1s"], keys=b"q", press_after=2.5)
    assert code == 0
    assert "done" in output


def test_exec_runs_when_the_time_is_up(tmp_path):
    marker = tmp_path / "fired"
    code, _ = drive(["1s", "-x", "--exec", f"touch {marker}"], timeout=20.0)
    assert code == 0
    for _ in range(50):  # the command is detached, so give it a moment
        if marker.exists():
            break
        time.sleep(0.1)
    assert marker.exists()


def test_the_bell_is_rung():
    _, output = drive(["1s", "-x", "--bell"], timeout=20.0)
    assert "\a" in output


@pytest.mark.parametrize(
    "args",
    [
        ["-s", "shrink"],
        ["-s", "ring"],
        ["-t", "mono"],
        ["-c", "#ff8800"],
        ["-d", "--direction", "ccw"],
        ["--color-mode", "none"],
        ["--color-mode", "256"],
        ["--size", "0.4", "--aspect", "1.6"],
    ],
)
def test_option_combinations_all_run(args):
    code, output = drive(["30m", *args], keys=b"q")
    assert code == 0
    assert any(glyph in output for glyph in "▀▄█")


def test_ctrl_c_quits_without_a_traceback():
    code, output = drive(["30m"], keys=b"\x03")
    assert code == 130
    assert "Traceback" not in output


def test_being_killed_still_hands_the_terminal_back():
    """A `kill` must not leave the caller's shell on the alternate screen."""
    import signal as signal_module

    code, output = drive(["30m"], signal_after=signal_module.SIGTERM)
    assert code == 128 + signal_module.SIGTERM
    assert output.rstrip().endswith(ALT_SCREEN_OFF + "\x1b[0m")


@pytest.mark.parametrize("size", [(6, 20), (60, 200), (10, 14)])
def test_awkward_window_sizes_do_not_crash(size):
    code, _ = drive(["30m"], keys=b"q", size=size)
    assert code == 0
