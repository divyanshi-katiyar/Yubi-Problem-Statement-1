"""Domain models for bond term sheets, market data, cash flows, and pricing results."""

from __future__ import annotations

from datetime import date
from typing import Optional
from pydantic import BaseModel, Field, model_validator

from src.domain.conventions import (
    BusinessDayConvention,
    CalendarName,
    CouponFrequency,
    DayCountConvention,
    StubType,
)


class StepCoupon(BaseModel):
    """Defines a coupon rate effective from `effective_date` onward."""
    effective_date: date
    coupon_rate: float = Field(..., ge=0.0, le=1.0, description="Annualized coupon rate as decimal (e.g. 0.075 for 7.5%)")


class AmortizationEntry(BaseModel):
    """Defines a principal redemption fraction on a specific payment date."""
    payment_date: date
    principal_fraction: float = Field(..., gt=0.0, le=1.0, description="Fraction of original face value redeemed")


class BondTermSheet(BaseModel):
    """Complete, convention-aware bond term sheet."""
    bond_id: str = Field(default="YUBI-BOND-001", min_length=1)
    face_value: float = Field(default=100.0, gt=0.0)
    issue_date: date
    maturity_date: date
    coupon_rate: float = Field(default=0.075, ge=0.0, le=1.0, description="Annualized coupon rate (decimal)")
    frequency: CouponFrequency = CouponFrequency.SEMI_ANNUAL
    day_count: DayCountConvention = DayCountConvention.ACT_365F
    business_day_convention: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    calendar: CalendarName = CalendarName.INDIA_NSE
    stub_type: StubType = StubType.SHORT_FIRST
    first_coupon_date: Optional[date] = None
    ex_dividend_days: int = Field(default=0, ge=0, le=30)
    is_floating: bool = False
    spread_bps: float = Field(default=0.0, description="Floating spread in basis points")
    step_coupons: list[StepCoupon] = Field(default_factory=list)
    amortization_schedule: list[AmortizationEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dates_and_schedules(self) -> "BondTermSheet":
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be strictly after issue_date")
        if self.first_coupon_date is not None:
            if not (self.issue_date < self.first_coupon_date <= self.maturity_date):
                raise ValueError("first_coupon_date must lie in (issue_date, maturity_date]")
        if self.frequency == CouponFrequency.ZERO and self.coupon_rate != 0.0:
            raise ValueError("Zero-coupon bond must have coupon_rate == 0.0")
        if self.amortization_schedule:
            total_frac = sum(a.principal_fraction for a in self.amortization_schedule)
            if abs(total_frac - 1.0) > 1e-6:
                raise ValueError(
                    f"Amortization principal_fraction must sum to 1.0, got {total_frac:.8f}"
                )
        return self


class ZeroCurvePoint(BaseModel):
    tenor_years: float = Field(..., gt=0.0)
    zero_rate: float = Field(..., ge=-0.10, le=1.0)


class MarketData(BaseModel):
    """Market data snapshot for pricing."""
    settlement_date: date
    ytm: Optional[float] = Field(default=None, ge=-0.10, le=2.0, description="Annualized yield to maturity (decimal)")
    clean_price: Optional[float] = Field(default=None, gt=0.0, description="Observed clean price per face_value")
    benchmark_index_rate: float = Field(default=0.065, ge=-0.05, le=1.0, description="Reference rate for FRNs")
    zero_curve: list[ZeroCurvePoint] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_pricing_input(self) -> "MarketData":
        if self.ytm is None and self.clean_price is None and not self.zero_curve:
            raise ValueError("Provide at least one of: ytm, clean_price, or zero_curve")
        return self


class CashFlowItem(BaseModel):
    period_index: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    day_count_fraction: float
    coupon_rate: float
    coupon_amount: float
    principal_amount: float
    total_cash_flow: float
    remaining_notional: float
    discount_factor: float
    present_value: float
    is_ex_dividend: bool = False


class PricingResult(BaseModel):
    bond_id: str
    settlement_date: date
    clean_price: float
    dirty_price: float
    accrued_interest: float
    ytm: float
    macaulay_duration: float
    modified_duration: float
    effective_duration: float
    dv01: float
    convexity: float
    z_spread_bps: Optional[float] = None
    parity_error: float = Field(description="|Decimal_dirty - Float64_dirty| numerical parity check")
    cash_flows: list[CashFlowItem]
    warnings: list[str] = Field(default_factory=list)
