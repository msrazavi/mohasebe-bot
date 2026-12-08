from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal
from zoneinfo import ZoneInfo

from app.calendar import jalali_day, saturday_index

Status = Literal["completed", "not_done", "unanswered"]
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789.")


class RuleError(ValueError):
    pass


@dataclass(frozen=True)
class Schedule:
    frequency: str
    days: tuple[int, ...]
    clock: time
    deadline_minutes: int | None
    followups: int
    interval_minutes: int

    def __post_init__(self):
        limits = {"daily": 0, "weekly": 7, "monthly": 31}
        if self.frequency not in limits:
            raise RuleError("تناوب معتبر نیست.")
        limit = limits[self.frequency]
        if (not limit and self.days) or (
            limit and (not self.days or any(not 1 <= day <= limit for day in self.days))
        ):
            raise RuleError(f"حداقل یک روز معتبر انتخاب کن (۱ تا {limit}).")
        if self.deadline_minutes is not None and not 1 <= self.deadline_minutes <= 1440:
            raise RuleError("مهلت باید بین ۱ تا ۱۴۴۰ دقیقه باشد.")
        if not 0 <= self.followups <= 3 or not 1 <= self.interval_minutes <= 1440:
            raise RuleError("تعداد پیگیری ۰ تا ۳ و فاصله ۱ تا ۱۴۴۰ دقیقه است.")

    def matches(self, day: date) -> bool:
        return (
            self.frequency == "daily"
            or self.frequency == "weekly"
            and saturday_index(day) + 1 in self.days
            or self.frequency == "monthly"
            and jalali_day(day) in self.days
        )

    def timing(self, day: date, zone: ZoneInfo) -> tuple[datetime, datetime | None]:
        due = datetime.combine(day, self.clock, zone).astimezone(UTC)
        return due, (
            due + timedelta(minutes=self.deadline_minutes)
            if self.deadline_minutes is not None
            else None
        )

    def reminders(self, due: datetime, deadline: datetime | None):
        window_end = deadline or due + timedelta(
            minutes=self.followups * self.interval_minutes + 30
        )
        for ordinal in range(self.followups + 1):
            run = due + timedelta(minutes=ordinal * self.interval_minutes)
            if run >= window_end:
                break
            next_slot = run + timedelta(minutes=self.interval_minutes)
            expiry = min(window_end, next_slot) if ordinal < self.followups else window_end
            yield ordinal, run, expiry


def measurement(raw: str) -> Decimal | None:
    value = raw.strip().translate(DIGITS)
    if value in {"-", "—", ""}:
        return None
    try:
        number = Decimal(value)
        if (
            not number.is_finite()
            or not 0 <= number <= 999999999
            or (isinstance(exponent := number.as_tuple().exponent, int) and exponent < -3)
        ):
            raise InvalidOperation
        return number
    except InvalidOperation:
        raise RuleError("مقدار باید عددی بین ۰ تا ۹۹۹۹۹۹۹۹۹ با حداکثر سه رقم اعشار باشد.") from None


@dataclass(frozen=True)
class Summary:
    due: int
    completed: int
    not_done: int
    unanswered: int
    current: int
    best: int

    @property
    def percent(self) -> int:
        return round(100 * self.completed / self.due) if self.due else 0


def summarize(window: list[str], history: list[tuple[str, bool]]) -> Summary:
    current = best = 0
    for status, closed in history:
        if status == "completed":
            current += 1
            best = max(best, current)
        elif status == "not_done" or status == "unanswered" and closed:
            current = 0
    return Summary(
        len(window),
        window.count("completed"),
        window.count("not_done"),
        window.count("unanswered"),
        current,
        best,
    )
