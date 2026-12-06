"""Deterministic cash-flow schedule generator supporting stubs, step-ups, FRNs, and amortization."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from src.domain.conventions import (
    CouponFrequency,
    StubType,
    adjust_business_day,
)
from src.domain.models import BondTermSheet
from src.engine.daycount import year_fraction


def _add_months(d: date, months: int) -> date:
    """Add `months` to `d`, clamping to the last day of the target month."""
    month_index = (d.month - 1) + months
    year = d.year + month_index // 12
    month = (month_index % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, last_day))


@dataclass(frozen=True)
class RawCashFlowPeriod:
    period_index: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    day_count_fraction: float
    coupon_rate: float
    coupon_amount: float
    principal_amount: float
    remaining_notional: float


def _generate_unadjusted_dates(term: BondTermSheet) -> list[date]:
    """Generate unadjusted coupon period boundary dates from issue_date to maturity_date."""
    if term.frequency == CouponFrequency.ZERO:
        return [term.issue_date, term.maturity_date]

    step_months = 12 // term.frequency.value

    # If explicit first_coupon_date is provided, build forward from first_coupon_date
    if term.first_coupon_date is not None:
        dates = [term.issue_date, term.first_coupon_date]
        cur = term.first_coupon_date
        while cur < term.maturity_date:
            nxt = _add_months(cur, step_months)
            if nxt >= term.maturity_date:
                dates.append(term.maturity_date)
                break
            dates.append(nxt)
            cur = nxt
        return dates

    # Backward generation from maturity_date (standard for SHORT_FIRST / LONG_FIRST)
    if term.stub_type in (StubType.NONE, StubType.SHORT_FIRST, StubType.LONG_FIRST):
        rev_dates = [term.maturity_date]
        cur = term.maturity_date
        while True:
            prev = _add_months(cur, -step_months)
            if prev <= term.issue_date:
                break
            rev_dates.append(prev)
            cur = prev

        if term.stub_type == StubType.LONG_FIRST and len(rev_dates) >= 2 and rev_dates[-1] > term.issue_date:
            # Merge the short first stub into the following period
            rev_dates.pop()

        rev_dates.append(term.issue_date)
        rev_dates.reverse()
        return rev_dates

    # Forward generation from issue_date (SHORT_LAST / LONG_LAST)
    fwd_dates = [term.issue_date]
    cur = term.issue_date
    while True:
        nxt = _add_months(cur, step_months)
        if nxt >= term.maturity_date:
            break
        fwd_dates.append(nxt)
        cur = nxt

    if term.stub_type == StubType.LONG_LAST and len(fwd_dates) >= 2 and fwd_dates[-1] < term.maturity_date:
        fwd_dates.pop()

    fwd_dates.append(term.maturity_date)
    return fwd_dates


def _effective_coupon_rate(term: BondTermSheet, period_start: date, benchmark_rate: float) -> float:
    """Resolve the annualized coupon rate for a given period."""
    if term.frequency == CouponFrequency.ZERO:
        return 0.0
    if term.is_floating:
        return max(0.0, benchmark_rate + term.spread_bps / 10_000.0)
    if term.step_coupons:
        applicable = [sc for sc in term.step_coupons if sc.effective_date <= period_start]
        if applicable:
            applicable.sort(key=lambda sc: sc.effective_date)
            return applicable[-1].coupon_rate
    return term.coupon_rate


def generate_schedule(
    term: BondTermSheet,
    benchmark_index_rate: float = 0.065,
) -> list[RawCashFlowPeriod]:
    """Generate the complete deterministic cash-flow schedule for a bond."""
    unadjusted = _generate_unadjusted_dates(term)
    n_periods = len(unadjusted) - 1

    # Map amortization entries to the closest matching period end date
    amort_map: dict[int, float] = {}
    if term.amortization_schedule:
        for entry in term.amortization_schedule:
            best_idx = min(
                range(n_periods),
                key=lambda i: abs((unadjusted[i + 1] - entry.payment_date).days),
            )
            amort_map[best_idx] = amort_map.get(best_idx, 0.0) + entry.principal_fraction * term.face_value
    else:
        amort_map[n_periods - 1] = term.face_value

    periods: list[RawCashFlowPeriod] = []
    remaining_notional = term.face_value

    for i in range(n_periods):
        accrual_start = unadjusted[i]
        accrual_end = unadjusted[i + 1]
        payment_date = adjust_business_day(
            accrual_end,
            term.business_day_convention,
            term.calendar,
        )

        dcf = year_fraction(
            accrual_start,
            accrual_end,
            term.day_count,
            ref_start=accrual_start,
            ref_end=accrual_end,
            frequency=term.frequency,
        )

        rate = _effective_coupon_rate(term, accrual_start, benchmark_index_rate)
        coupon_amt = remaining_notional * rate * dcf
        principal_amt = amort_map.get(i, 0.0)
        remaining_notional = max(0.0, remaining_notional - principal_amt)

        periods.append(
            RawCashFlowPeriod(
                period_index=i + 1,
                accrual_start=accrual_start,
                accrual_end=accrual_end,
                payment_date=payment_date,
                day_count_fraction=dcf,
                coupon_rate=rate,
                coupon_amount=coupon_amt,
                principal_amount=principal_amt,
                remaining_notional=remaining_notional,
            )
        )

    return periods
