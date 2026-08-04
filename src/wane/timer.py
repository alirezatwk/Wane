"""The countdown itself: a small state machine over a monotonic clock."""

from __future__ import annotations


class Countdown:
    """Time remaining, which may be running down or held.

    All methods take the current monotonic time rather than reading the clock
    themselves, so a single frame sees one consistent instant — and so the whole
    thing is trivially testable without sleeping.
    """

    def __init__(self, total: float, now: float, *, running: bool = True) -> None:
        if total <= 0:
            raise ValueError("total must be positive")
        self.total = float(total)
        self._held = float(total)
        self._deadline: float | None = now + float(total) if running else None

    @property
    def running(self) -> bool:
        return self._deadline is not None

    def remaining(self, now: float) -> float:
        if self._deadline is None:
            return self._held
        return max(0.0, self._deadline - now)

    def fraction(self, now: float) -> float:
        """Share of the total still left, in ``[0, 1]``."""
        if self.total <= 0:
            return 0.0
        return min(1.0, max(0.0, self.remaining(now) / self.total))

    def finished(self, now: float) -> bool:
        return self.remaining(now) <= 0.0

    def pause(self, now: float) -> None:
        if self._deadline is not None:
            self._held = self.remaining(now)
            self._deadline = None

    def resume(self, now: float) -> None:
        if self._deadline is None and self._held > 0.0:
            self._deadline = now + self._held

    def toggle(self, now: float) -> None:
        if self.running:
            self.pause(now)
        else:
            self.resume(now)

    def reset(self, now: float) -> None:
        """Refill to the total, keeping the running state."""
        self._set(self.total, now)

    def adjust(self, delta: float, now: float) -> None:
        """Add (or, negatively, remove) time.

        Growing past the original total grows the total too, so the face never
        has to depict more than a full circle. Adding time to a spent timer
        starts it going again.
        """
        updated = max(0.0, self.remaining(now) + delta)
        self.total = max(self.total, updated)
        self._set(updated, now)

    def _set(self, remaining: float, now: float) -> None:
        if self._deadline is None:
            self._held = remaining
        else:
            self._deadline = now + remaining
