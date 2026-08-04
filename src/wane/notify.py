"""Ways of getting your attention once the circle is gone."""

from __future__ import annotations

import shutil
import subprocess
import sys


def bell() -> None:
    """Ring the terminal bell, whatever that means on this setup."""
    try:
        sys.stdout.write("\a")
        sys.stdout.flush()
    except (OSError, ValueError):  # pragma: no cover - terminal went away
        pass


def desktop(title: str, body: str) -> bool:
    """Post a desktop notification. Returns whether anything was launched."""
    if shutil.which("notify-send"):
        return _spawn(["notify-send", "--app-name=wane", title, body])
    if shutil.which("terminal-notifier"):
        return _spawn(["terminal-notifier", "-title", title, "-message", body])
    if shutil.which("osascript"):
        script = f"display notification {_applescript(body)} with title {_applescript(title)}"
        return _spawn(["osascript", "-e", script])
    return False


def run_command(command: str) -> bool:
    """Run a shell command, detached, ignoring whatever it has to say."""
    return _spawn(command, shell=True)


def _spawn(command: list[str] | str, *, shell: bool = False) -> bool:
    try:
        subprocess.Popen(  # noqa: S603 - the command is the user's own
            command,
            shell=shell,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except (OSError, ValueError):
        return False
    return True


def _applescript(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
