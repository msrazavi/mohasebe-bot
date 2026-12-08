from datetime import UTC, date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.calendar import format_date, month_start, parse_date, week_start
from app.domain import RuleError, Schedule, measurement, summarize


def test_active_days():
    saturday = date(2026, 12, 5)
    assert Schedule("daily", (), time(), None, 0, 30).matches(saturday)
    weekly = Schedule("weekly", (1, 7), time(), None, 0, 30)
    assert weekly.matches(saturday) and weekly.matches(date(2026, 12, 4))
    assert not weekly.matches(date(2026, 12, 6))
    monthly = Schedule("monthly", (31,), time(), None, 0, 30)
    assert monthly.matches(parse_date("1405/06/31"))
    assert not monthly.matches(parse_date("1405/07/30"))


def test_jalali_conversion_and_period_boundaries():
    assert parse_date("1405/01/01") == date(2026, 3, 21)
    assert format_date(date(2026, 3, 20)) == "۱۴۰۴/۱۲/۲۹"
    assert parse_date("1403-12-30") == date(2025, 3, 20)
    with pytest.raises(ValueError):
        parse_date("1404/12/30")
    assert week_start(date(2026, 3, 20)) == date(2026, 3, 14)
    assert week_start(date(2026, 3, 22)) == date(2026, 3, 21)
    assert month_start(date(2026, 3, 22)) == date(2026, 3, 21)
    schedule = Schedule("daily", (), time(8), None, 0, 30)
    assert schedule.timing(date(2026, 3, 21), ZoneInfo("Asia/Tehran"))[0].hour == 4


def test_dst_and_timezones():
    schedule = Schedule("daily", (), time(2, 30), 90, 3, 30)
    new_york = ZoneInfo("America/New_York")
    due, deadline = schedule.timing(date(2026, 3, 8), new_york)
    assert due == datetime(2026, 3, 8, 7, 30, tzinfo=UTC)
    assert deadline == datetime(2026, 3, 8, 9, tzinfo=UTC)
    assert schedule.timing(date(2026, 3, 8), ZoneInfo("Asia/Tehran"))[0] != due
    early = Schedule("daily", (), time(1, 30), None, 0, 30)
    assert early.timing(date(2026, 11, 1), new_york)[0].hour == 5


def test_reminder_expiration_and_maximum():
    now = datetime(2026, 12, 8, tzinfo=UTC)
    single = Schedule("daily", (), time(), None, 0, 30)
    assert len(list(single.reminders(now, None))) == 1
    reminder = Schedule("daily", (), time(), 145, 3, 30)
    due, deadline = reminder.timing(now.date(), ZoneInfo("UTC"))
    slots = list(reminder.reminders(due, deadline))
    assert len(slots) == 4 and slots[0][2] == slots[1][1] and slots[-1][2] == deadline
    with pytest.raises(RuleError):
        Schedule("daily", (), time(), None, 4, 30)


def test_report_and_measurement():
    data = summarize(
        ["completed", "unanswered", "completed"],
        [("completed", True), ("unanswered", True), ("completed", True), ("unanswered", False)],
    )
    assert (data.percent, data.current, data.best) == (67, 1, 1)
    assert measurement("۲٫۵") == Decimal("2.5")
    assert measurement("-") is None
    with pytest.raises(RuleError):
        measurement("NaN")
