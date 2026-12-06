"""Core pricing invariant tests: Clean/Dirty identity, Par-Bond, Monotonicity, Round-Trip, Parity."""

from datetime import date
import pytest

from src.domain.conventions import (
    BusinessDayConvention,
    CalendarName,
    CouponFrequency,
    DayCountConvention,
    StubType,
)
from src.domain.models import AmortizationEntry, BondTermSheet, MarketData
from src.engine.pricer import price_bond


def _sample_term_sheet() -> BondTermSheet:
    return BondTermSheet(
        bond_id="TEST-PAR-01",
        face_value=100.0,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2030, 1, 15),
        coupon_rate=0.08,
        frequency=CouponFrequency.SEMI_ANNUAL,
        day_count=DayCountConvention.THIRTY_360_US,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
        calendar=CalendarName.NONE,
        stub_type=StubType.NONE,
    )


def test_clean_dirty_accrued_identity() -> None:
    """Invariant 1: Dirty Price == Clean Price + Accrued Interest."""
    term = _sample_term_sheet()
    market = MarketData(settlement_date=date(2026, 4, 10), ytm=0.075)
    res = price_bond(term, market)
    assert abs(res.dirty_price - (res.clean_price + res.accrued_interest)) < 1e-12
    assert res.parity_error < 1e-10


def test_par_bond_identity() -> None:
    """Invariant 2: On a coupon date with coupon_rate == ytm, Clean == Dirty == Face Value."""
    term = _sample_term_sheet()
    market = MarketData(settlement_date=date(2026, 1, 15), ytm=0.08)
    res = price_bond(term, market)
    assert abs(res.accrued_interest) < 1e-12
    assert abs(res.clean_price - 100.0) < 1e-9
    assert abs(res.dirty_price - 100.0) < 1e-9


def test_price_yield_monotonicity_and_round_trip() -> None:
    """Invariant 3: Price is strictly decreasing in YTM, and YTM(Price(y)) == y."""
    term = _sample_term_sheet()
    yields = [0.02, 0.05, 0.08, 0.12, 0.18]
    prices = []
    for y in yields:
        res = price_bond(term, MarketData(settlement_date=date(2026, 3, 1), ytm=y))
        prices.append(res.clean_price)
        # Round-trip from clean_price back to YTM
        rt = price_bond(term, MarketData(settlement_date=date(2026, 3, 1), clean_price=res.clean_price))
        assert abs(rt.ytm - y) < 1e-10

    assert all(prices[i] > prices[i + 1] for i in range(len(prices) - 1))


def test_amortization_conservation() -> None:
    """Invariant 5: Sum of principal repayments equals face_value."""
    term = BondTermSheet(
        bond_id="AMORT-01",
        face_value=1000.0,
        issue_date=date(2025, 1, 15),
        maturity_date=date(2028, 1, 15),
        coupon_rate=0.085,
        frequency=CouponFrequency.ANNUAL,
        day_count=DayCountConvention.ACT_365F,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
        calendar=CalendarName.NONE,
        amortization_schedule=[
            AmortizationEntry(payment_date=date(2026, 1, 15), principal_fraction=0.25),
            AmortizationEntry(payment_date=date(2027, 1, 15), principal_fraction=0.35),
            AmortizationEntry(payment_date=date(2028, 1, 15), principal_fraction=0.40),
        ],
    )
    res = price_bond(term, MarketData(settlement_date=date(2025, 6, 1), ytm=0.08))
    total_principal = sum(cf.principal_amount for cf in res.cash_flows)
    assert abs(total_principal - 1000.0) < 1e-6


def test_deterministic_reproducibility() -> None:
    """Invariant 6: Identical inputs produce bit-for-bit identical outputs."""
    term = _sample_term_sheet()
    market = MarketData(settlement_date=date(2026, 4, 10), ytm=0.0725)
    r1 = price_bond(term, market)
    r2 = price_bond(term, market)
    assert r1.model_dump() == r2.model_dump()
