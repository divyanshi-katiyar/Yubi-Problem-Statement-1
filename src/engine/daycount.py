"""Exact day-count fraction (DCF) implementations per ISDA, ICMA, and SIFMA standards."""

from __future__ import annotations

import calendar
from datetime import date
from typing import Optional

from src.domain.conventions import CouponFrequency, DayCountConvention


def _is_leap(year: int) -> bool:
    return calendar.isleap(year)


def year_fraction(
    start: date,
    end: date,
    convention: DayCountConvention,
    ref_start: Optional[date] = None,
    ref_end: Optional[date] = None,
    frequency: CouponFrequency = CouponFrequency.SEMI_ANNUAL,
) -> float:
    """Compute the exact day-count fraction between `start` and `end`.

    Raises ValueError if `end < start`. Returns 0.0 if `end == start`.
    """
    if end < start:
        raise ValueError(f"end date {end} cannot be before start date {start}")
    if end == start:
        return 0.0

    if convention == DayCountConvention.ACT_365F:
        return (end - start).days / 365.0

    if convention == DayCountConvention.ACT_360:
        return (end - start).days / 360.0

    if convention == DayCountConvention.ACT_ACT_ISDA:
        if start.year == end.year:
            denom = 366.0 if _is_leap(start.year) else 365.0
            return (end - start).days / denom

        total = 0.0
        # First partial year
        year_end = date(start.year + 1, 1, 1)
        denom_start = 366.0 if _is_leap(start.year) else 365.0
        total += (year_end - start).days / denom_start

        # Full intermediate years
        for y in range(start.year + 1, end.year):
            total += 1.0

        # Final partial year
        year_start = date(end.year, 1, 1)
        denom_end = 366.0 if _is_leap(end.year) else 365.0
        total += (end - year_start).days / denom_end
        return total

    if convention == DayCountConvention.ACT_ACT_ICMA:
        freq = frequency.value if frequency != CouponFrequency.ZERO else 1
        r_start = ref_start or start
        r_end = ref_end or end
        ref_days = (r_end - r_start).days
        if ref_days <= 0:
            return (end - start).days / 365.0
        return (end - start).days / (freq * ref_days)

    if convention == DayCountConvention.THIRTY_360_US:
        d1, m1, y1 = start.day, start.month, start.year
        d2, m2, y2 = end.day, end.month, end.year

        # End-of-February adjustments (ISDA 30/360 US)
        if m1 == 2 and d1 == calendar.monthrange(y1, 2)[1]:
            if m2 == 2 and d2 == calendar.monthrange(y2, 2)[1]:
                d2 = 30
            d1 = 30

        if d2 == 31 and d1 in (30, 31):
            d2 = 30
        if d1 == 31:
            d1 = 30

        return ((360 * (y2 - y1)) + (30 * (m2 - m1)) + (d2 - d1)) / 360.0

    if convention == DayCountConvention.THIRTY_E_360:
        d1, m1, y1 = min(start.day, 30), start.month, start.year
        d2, m2, y2 = min(end.day, 30), end.month, end.year
        return ((360 * (y2 - y1)) + (30 * (m2 - m1)) + (d2 - d1)) / 360.0

    raise ValueError(f"Unsupported day-count convention: {convention}")
