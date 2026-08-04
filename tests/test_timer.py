import pytest

from wane.timer import Countdown


def test_starts_full_and_running():
    timer = Countdown(60, now=100.0)
    assert timer.running
    assert timer.remaining(100.0) == 60
    assert timer.fraction(100.0) == 1.0


def test_can_start_held():
    timer = Countdown(60, now=100.0, running=False)
    assert not timer.running
    assert timer.remaining(1_000.0) == 60


def test_runs_down_with_the_clock():
    timer = Countdown(60, now=0.0)
    assert timer.remaining(15.0) == 45
    assert timer.fraction(15.0) == pytest.approx(0.75)


def test_never_reports_negative_time():
    timer = Countdown(60, now=0.0)
    assert timer.remaining(500.0) == 0.0
    assert timer.fraction(500.0) == 0.0
    assert timer.finished(500.0)


def test_pausing_freezes_the_remainder():
    timer = Countdown(60, now=0.0)
    timer.pause(20.0)
    assert not timer.running
    assert timer.remaining(20.0) == 40
    assert timer.remaining(9_999.0) == 40  # no matter how long you leave it


def test_resuming_picks_up_where_it_stopped():
    timer = Countdown(60, now=0.0)
    timer.pause(20.0)
    timer.resume(1_000.0)
    assert timer.running
    assert timer.remaining(1_010.0) == 30


def test_toggle_goes_both_ways():
    timer = Countdown(60, now=0.0)
    timer.toggle(10.0)
    assert not timer.running
    timer.toggle(10.0)
    assert timer.running


def test_a_spent_timer_will_not_resume_on_its_own():
    timer = Countdown(60, now=0.0)
    timer.pause(60.0)
    timer.resume(60.0)
    assert not timer.running


def test_reset_refills_without_changing_the_running_state():
    timer = Countdown(60, now=0.0)
    timer.reset(30.0)
    assert timer.running
    assert timer.remaining(30.0) == 60

    timer.pause(40.0)
    timer.reset(40.0)
    assert not timer.running
    assert timer.remaining(999.0) == 60


def test_adding_time_extends_the_deadline():
    timer = Countdown(600, now=0.0)
    timer.adjust(60.0, now=100.0)
    assert timer.remaining(100.0) == 560
    assert timer.total == 600  # still fits inside a full circle


def test_adding_past_the_original_total_grows_the_circle():
    timer = Countdown(60, now=0.0)
    timer.adjust(60.0, now=0.0)
    assert timer.remaining(0.0) == 120
    assert timer.total == 120
    assert timer.fraction(0.0) == 1.0


def test_removing_time_stops_at_zero():
    timer = Countdown(60, now=0.0)
    timer.adjust(-600.0, now=0.0)
    assert timer.remaining(0.0) == 0.0
    assert timer.finished(0.0)


def test_adding_time_to_a_spent_running_timer_starts_it_again():
    timer = Countdown(60, now=0.0)
    assert timer.finished(60.0)
    timer.adjust(60.0, now=60.0)
    assert not timer.finished(60.0)
    assert timer.remaining(70.0) == 50


def test_adjusting_while_paused_keeps_it_paused():
    timer = Countdown(60, now=0.0)
    timer.pause(10.0)
    timer.adjust(30.0, now=10.0)
    assert not timer.running
    assert timer.remaining(500.0) == 80


def test_a_zero_or_negative_total_is_refused():
    for total in (0, -1):
        with pytest.raises(ValueError):
            Countdown(total, now=0.0)
