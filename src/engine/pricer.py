"""Deterministic bond pricer, YTM/Z-spread solvers, risk sensitivities, and Decimal parity check."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, getcontext
import math
from typing import Optional

from src.domain.conventions import CouponFrequency
from src.domain.models import (
    BondTermSheet,
    CashFlowItem,
    MarketData,
    PricingResult,
    ZeroCurvePoint,
)
from src.engine.daycount import year_fraction
from src.engine.schedule import RawCashFlowPeriod, generate_schedule

getcontext().prec = 28


def _interpolate_zero_rate(curve: list[ZeroCurvePoint], t: float) -> float:
    """Linear interpolation with flat extrapolation on sorted zero-curve points."""
    pts = sorted(curve, key=lambda p: p.tenor_years)
    if t <= pts[0].tenor_years:
        return pts[0].zero_rate
    if t >= pts[-1].tenor_years:
        return pts[-1].zero_rate
    for i in range(len(pts) - 1):
        t0, r0 = pts[i].tenor_years, pts[i].zero_rate
        t1, r1 = pts[i + 1].tenor_years, pts[i + 1].zero_rate
        if t0 <= t <= t1:
            w = (t - t0) / (t1 - t0)
            return r0 + w * (r1 - r0)
    return pts[-1].zero_rate


def _discount_factor_ytm(ytm: float, t_years: float, freq: int) -> float:
    """Standard street-convention compounding discount factor."""
    if t_years <= 0.0:
        return 1.0
    if freq <= 0:
        return math.pow(1.0 + ytm, -t_years)
    return math.pow(1.0 + ytm / freq, -freq * t_years)


def _compute_accrued_interest(
    term: BondTermSheet,
    schedule: list[RawCashFlowPeriod],
    settlement_date: date,
) -> tuple[float, Optional[RawCashFlowPeriod], bool]:
    """Compute accrued interest and identify the current accrual period and ex-dividend flag."""
    if term.frequency == CouponFrequency.ZERO:
        return 0.0, None, False

    for p in schedule:
        if p.accrual_start <= settlement_date < p.accrual_end:
            ex_div_cutoff = p.payment_date - timedelta(days=term.ex_dividend_days)
            is_ex_div = term.ex_dividend_days > 0 and settlement_date >= ex_div_cutoff

            if is_ex_div:
                # Negative accrued interest during ex-dividend window
                dcf_rem = year_fraction(
                    settlement_date,
                    p.accrual_end,
                    term.day_count,
                    ref_start=p.accrual_start,
                    ref_end=p.accrual_end,
                    frequency=term.frequency,
                )
                notional_base = p.remaining_notional + p.principal_amount
                return -notional_base * p.coupon_rate * dcf_rem, p, True

            dcf_accrued = year_fraction(
                p.accrual_start,
                settlement_date,
                term.day_count,
                ref_start=p.accrual_start,
                ref_end=p.accrual_end,
                frequency=term.frequency,
            )
            notional_base = p.remaining_notional + p.principal_amount
            return notional_base * p.coupon_rate * dcf_accrued, p, False

    return 0.0, None, False


def _price_from_ytm_raw(
    future_flows: list[tuple[float, float]],
    ytm: float,
    freq: int,
) -> float:
    """Compute dirty price from (t_years, cash_flow) pairs."""
    return sum(cf * _discount_factor_ytm(ytm, t, freq) for t, cf in future_flows)


def _solve_ytm(
    future_flows: list[tuple[float, float]],
    target_dirty_price: float,
    freq: int,
    initial_guess: float = 0.07,
) -> float:
    """Solve for YTM using Newton-Raphson with Brent/bisection fallback."""
    y = initial_guess
    tol = 1e-12

    # Phase 1: Newton-Raphson
    for _ in range(50):
        f_val = -target_dirty_price
        df_val = 0.0
        for t, cf in future_flows:
            if freq <= 0:
                df = math.pow(1.0 + y, -t)
                f_val += cf * df
                df_val -= t * cf * df / (1.0 + y)
            else:
                base = 1.0 + y / freq
                if base <= 1e-12:
                    break
                df = math.pow(base, -freq * t)
                f_val += cf * df
                df_val -= t * cf * df / base

        if abs(f_val) < tol:
            return y
        if abs(df_val) < 1e-14:
            break
        y_next = y - f_val / df_val
        if -0.95 < y_next < 5.0:
            y = y_next
        else:
            break

    # Phase 2: Bisection fallback on [-0.90, 2.00]
    lo, hi = -0.90, 2.00
    f_lo = _price_from_ytm_raw(future_flows, lo, freq) - target_dirty_price
    f_hi = _price_from_ytm_raw(future_flows, hi, freq) - target_dirty_price
    if f_lo * f_hi > 0:
        raise ValueError(
            f"Cannot bracket YTM for target dirty price {target_dirty_price:.6f}"
        )

    for _ in range(100):
        mid = 0.5 * (lo + hi)
        f_mid = _price_from_ytm_raw(future_flows, mid, freq) - target_dirty_price
        if abs(f_mid) < tol or (hi - lo) < 1e-13:
            return mid
        if f_lo * f_mid <= 0:
            hi = mid
            f_hi = f_mid
        else:
            lo = mid
            f_lo = f_mid
    return 0.5 * (lo + hi)


def _solve_z_spread(
    future_flows: list[tuple[float, float]],
    zero_curve: list[ZeroCurvePoint],
    target_dirty_price: float,
) -> float:
    """Solve for constant Z-spread (in decimal) over the zero curve."""
    lo, hi = -0.50, 1.00

    def pv_with_spread(s: float) -> float:
        return sum(
            cf * math.exp(-(_interpolate_zero_rate(zero_curve, t) + s) * t)
            for t, cf in future_flows
        )

    f_lo = pv_with_spread(lo) - target_dirty_price
    f_hi = pv_with_spread(hi) - target_dirty_price
    if f_lo * f_hi > 0:
        return 0.0

    for _ in range(80):
        mid = 0.5 * (lo + hi)
        f_mid = pv_with_spread(mid) - target_dirty_price
        if abs(f_mid) < 1e-11 or (hi - lo) < 1e-12:
            return mid
        if f_lo * f_mid <= 0:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def price_bond(term: BondTermSheet, market: MarketData) -> PricingResult:
    """Price a bond deterministically and compute full risk sensitivities and parity check."""
    if market.settlement_date >= term.maturity_date:
        raise ValueError(
            f"settlement_date ({market.settlement_date}) must be strictly before maturity_date ({term.maturity_date})"
        )

    warnings: list[str] = []
    if market.settlement_date < term.issue_date:
        warnings.append("settlement_date is prior to issue_date (when-issued pricing)")

    schedule = generate_schedule(term, market.benchmark_index_rate)
    accrued, current_period, is_ex_div = _compute_accrued_interest(
        term, schedule, market.settlement_date
    )

    freq = term.frequency.value if term.frequency != CouponFrequency.ZERO else 1

    # Filter future cash flows (exclude current coupon if settlement is ex-dividend)
    future_periods: list[tuple[RawCashFlowPeriod, float, float]] = []
    for p in schedule:
        if p.payment_date <= market.settlement_date:
            continue
        t_years = year_fraction(
            market.settlement_date,
            p.payment_date,
            term.day_count,
            ref_start=p.accrual_start,
            ref_end=p.accrual_end,
            frequency=term.frequency,
        )
        cf_coupon = 0.0 if (is_ex_div and current_period and p.period_index == current_period.period_index) else p.coupon_amount
        total_cf = cf_coupon + p.principal_amount
        future_periods.append((p, t_years, total_cf))

    if not future_periods:
        raise ValueError("No future cash flows remain after settlement_date")

    future_flows = [(t, cf) for _, t, cf in future_periods]

    # Determine YTM and Dirty Price
    z_spread_bps: Optional[float] = None
    if market.ytm is not None:
        ytm = market.ytm
        dirty_price = _price_from_ytm_raw(future_flows, ytm, freq)
        clean_price = dirty_price - accrued
    elif market.clean_price is not None:
        clean_price = market.clean_price
        dirty_price = clean_price + accrued
        ytm = _solve_ytm(future_flows, dirty_price, freq, initial_guess=max(0.01, term.coupon_rate))
    else:
        # Price directly off the zero curve
        dirty_price = sum(
            cf * math.exp(-_interpolate_zero_rate(market.zero_curve, t) * t)
            for t, cf in future_flows
        )
        clean_price = dirty_price - accrued
        ytm = _solve_ytm(future_flows, dirty_price, freq, initial_guess=max(0.01, term.coupon_rate))

    if market.zero_curve:
        z_spread_bps = _solve_z_spread(future_flows, market.zero_curve, dirty_price) * 10_000.0

    # Decimal 28-digit parity verification
    dec_dirty = Decimal("0")
    dec_ytm = Decimal(str(ytm))
    dec_freq = Decimal(str(freq))
    for t, cf in future_flows:
        dec_t = Decimal(str(t))
        dec_cf = Decimal(str(cf))
        if term.frequency == CouponFrequency.ZERO:
            df = (Decimal("1") + dec_ytm) ** (-dec_t)
        else:
            df = (Decimal("1") + dec_ytm / dec_freq) ** (-dec_freq * dec_t)
        dec_dirty += dec_cf * df
    parity_error = abs(float(dec_dirty) - dirty_price)

    # Risk sensitivities: Macaulay Duration, Modified Duration, Convexity, DV01, Effective Duration
    mac_num = 0.0
    conv_num = 0.0
    cash_flow_items: list[CashFlowItem] = []

    for p, t_years, total_cf in future_periods:
        df = _discount_factor_ytm(ytm, t_years, freq)
        pv = total_cf * df
        mac_num += t_years * pv
        conv_num += t_years * (t_years + 1.0 / freq) * pv

        cf_coupon = 0.0 if (is_ex_div and current_period and p.period_index == current_period.period_index) else p.coupon_amount
        cash_flow_items.append(
            CashFlowItem(
                period_index=p.period_index,
                accrual_start=p.accrual_start,
                accrual_end=p.accrual_end,
                payment_date=p.payment_date,
                day_count_fraction=round(p.day_count_fraction, 8),
                coupon_rate=p.coupon_rate,
                coupon_amount=round(cf_coupon, 6),
                principal_amount=round(p.principal_amount, 6),
                total_cash_flow=round(total_cf, 6),
                remaining_notional=round(p.remaining_notional, 6),
                discount_factor=round(df, 8),
                present_value=round(pv, 6),
                is_ex_dividend=(is_ex_div and current_period is not None and p.period_index == current_period.period_index),
            )
        )

    macaulay_duration = mac_num / dirty_price if dirty_price > 0 else 0.0
    modified_duration = macaulay_duration / (1.0 + ytm / freq) if (1.0 + ytm / freq) > 0 else 0.0
    convexity = (
        conv_num / (dirty_price * math.pow(1.0 + ytm / freq, 2))
        if dirty_price > 0 and (1.0 + ytm / freq) > 0
        else 0.0
    )

    # Bump-and-reprice Effective Duration & DV01 (1 bp = 0.0001)
    dy = 0.0001
    p_up = _price_from_ytm_raw(future_flows, ytm + dy, freq)
    p_dn = _price_from_ytm_raw(future_flows, ytm - dy, freq)
    effective_duration = (p_dn - p_up) / (2.0 * dirty_price * dy) if dirty_price > 0 else 0.0
    dv01 = (p_dn - p_up) / 2.0

    return PricingResult(
        bond_id=term.bond_id,
        settlement_date=market.settlement_date,
        clean_price=clean_price,
        dirty_price=dirty_price,
        accrued_interest=accrued,
        ytm=ytm,
        macaulay_duration=macaulay_duration,
        modified_duration=modified_duration,
        effective_duration=effective_duration,
        dv01=dv01,
        convexity=convexity,
        z_spread_bps=z_spread_bps,
        parity_error=parity_error,
        cash_flows=cash_flow_items,
        warnings=warnings,
    )
