import re
from datetime import date, timedelta

import jdatetime  # type: ignore[import-untyped]

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def saturday_index(day: date) -> int:
    return (day.weekday() + 2) % 7


def jalali_day(day: date) -> int:
    return jdatetime.date.fromgregorian(date=day).day


def week_start(day: date) -> date:
    return day - timedelta(days=saturday_index(day))


def month_start(day: date) -> date:
    return day - timedelta(days=jalali_day(day) - 1)


def format_date(day: date) -> str:
    return jdatetime.date.fromgregorian(date=day).strftime("%Y/%m/%d").translate(PERSIAN_DIGITS)


def parse_date(normalized: str) -> date:
    if not re.fullmatch(r"1[0-9]{3}[-/][0-9]{1,2}[-/][0-9]{1,2}", normalized):
        raise ValueError("invalid Jalali date")
    year, month, day = map(int, re.split(r"[-/]", normalized))
    return jdatetime.date(year, month, day).togregorian()
