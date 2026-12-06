"""Unit and invariant tests for day-count conventions."""

from datetime import date
import pytest

from src.domain.conventions import CouponFrequency, DayCountConvention
from src.engine.daycount import year_fraction


@pytest.mark.parametrize(
    "conv",
    [
        DayCountConvention.ACT_365F,
        DayCountConvention.ACT_360,
        DayCountConvention.ACT_ACT_ISDA,
        DayCountConvention.THIRTY_360_US,
        DayCountConvention.THIRTY_E_360,
    ],
)
def test_daycount_additive_partitioning_invariant(conv: DayCountConvention) -> None:
    """Invariant 4: DCF(d1, d2) + DCF(d2, d3) == DCF(d1, d3) within a single period."""
    d1 = date(2024, 2, 15)
    d2 = date(2024, 5, 10)
    d3 = date(2024, 8, 15)
    lhs = year_fraction(d1, d2, conv) + year_fraction(d2, d3, conv)
    rhs = year_fraction(d1, d3, conv)
    assert abs(lhs - rhs) < 1e-12


def test_act_act_isda_leap_year_split() -> None:
    """Verify ACT/ACT ISDA splits across 2024 (leap, 366) and 2025 (non-leap, 365)."""
    d1 = date(2024, 7, 1)
    d2 = date(2025, 7, 1)
    dcf = year_fraction(d1, d2, DayCountConvention.ACT_ACT_ISDA)
    expected = (date(2025, 1, 1) - d1).days / 366.0 + (d2 - date(2025, 1, 1)).days / 365.0
    assert abs(dcf - expected) < 1e-12


def test_thirty_360_us_feb_end() -> None:
    """Verify 30/360 US end-of-February rule."""
    d1 = date(2024, 2, 29)
    d2 = date(2024, 3, 31)
    dcf = year_fraction(d1, d2, DayCountConvention.THIRTY_360_US)
    assert abs(dcf - 30.0 / 360.0) < 1e-12


def test_invalid_date_order_raises() -> None:
    with pytest.raises(ValueError):
        year_fraction(date(2025, 1, 2), date(2025, 1, 1), DayCountConvention.ACT_365F)
