"""Financial conventions: day-count, business-day adjustment, and holiday calendars."""

from __future__ import annotations

from datetime import date, timedelta
from enum import Enum
from typing import FrozenSet


class DayCountConvention(str, Enum):
    ACT_ACT_ICMA = "ACT/ACT_ICMA"
    ACT_ACT_ISDA = "ACT/ACT_ISDA"
    ACT_365F = "ACT/365F"
    ACT_360 = "ACT/360"
    THIRTY_360_US = "30/360_US"
    THIRTY_E_360 = "30E/360"


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


class CouponFrequency(int, Enum):
    ANNUAL = 1
    SEMI_ANNUAL = 2
    QUARTERLY = 4
    MONTHLY = 12
    ZERO = 0


class StubType(str, Enum):
    NONE = "NONE"
    SHORT_FIRST = "SHORT_FIRST"
    LONG_FIRST = "LONG_FIRST"
    SHORT_LAST = "SHORT_LAST"
    LONG_LAST = "LONG_LAST"


class CalendarName(str, Enum):
    NONE = "NONE"
    TARGET = "TARGET"
    INDIA_NSE = "INDIA_NSE"
    US_SIFMA = "US_SIFMA"


# Fixed-month-day holidays for deterministic calendar evaluation.
_FIXED_HOLIDAYS: dict[CalendarName, FrozenSet[tuple[int, int]]] = {
    CalendarName.NONE: frozenset(),
    CalendarName.TARGET: frozenset({
        (1, 1),    # New Year's Day
        (5, 1),    # Labour Day
        (12, 25),  # Christmas Day
        (12, 26),  # Boxing Day
    }),
    CalendarName.INDIA_NSE: frozenset({
        (1, 26),   # Republic Day
        (5, 1),    # Maharashtra Day
        (8, 15),   # Independence Day
        (10, 2),   # Gandhi Jayanti
        (12, 25),  # Christmas Day
    }),
    CalendarName.US_SIFMA: frozenset({
        (1, 1),    # New Year's Day
        (7, 4),    # Independence Day
        (11, 11),  # Veterans Day
        (12, 25),  # Christmas Day
    }),
}


def is_business_day(d: date, calendar: CalendarName = CalendarName.TARGET) -> bool:
    """Return True if `d` is a business day under the given calendar."""
    if calendar == CalendarName.NONE:
        return True
    if d.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    return (d.month, d.day) not in _FIXED_HOLIDAYS.get(calendar, frozenset())


def adjust_business_day(
    d: date,
    convention: BusinessDayConvention,
    calendar: CalendarName = CalendarName.TARGET,
) -> date:
    """Adjust `d` according to the business-day convention and holiday calendar."""
    if convention == BusinessDayConvention.UNADJUSTED or calendar == CalendarName.NONE:
        return d

    if is_business_day(d, calendar):
        return d

    if convention == BusinessDayConvention.FOLLOWING:
        cur = d
        while not is_business_day(cur, calendar):
            cur += timedelta(days=1)
        return cur

    if convention == BusinessDayConvention.PRECEDING:
        cur = d
        while not is_business_day(cur, calendar):
            cur -= timedelta(days=1)
        return cur

    if convention == BusinessDayConvention.MODIFIED_FOLLOWING:
        cur = d
        while not is_business_day(cur, calendar):
            cur += timedelta(days=1)
        if cur.month != d.month:
            cur = d
            while not is_business_day(cur, calendar):
                cur -= timedelta(days=1)
        return cur

    raise ValueError(f"Unsupported business day convention: {convention}")
