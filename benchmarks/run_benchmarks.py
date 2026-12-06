"""Reproducible benchmark suite for throughput, latency percentiles, and numerical parity."""

from __future__ import annotations

from datetime import date
import statistics
import time

from src.domain.conventions import (
    BusinessDayConvention,
    CalendarName,
    CouponFrequency,
    DayCountConvention,
    StubType,
)
from src.domain.models import BondTermSheet, MarketData
from src.engine.pricer import price_bond


def run_benchmark(n_bonds: int = 2000) -> None:
    term = BondTermSheet(
        bond_id="BENCH-10Y",
        face_value=100.0,
        issue_date=date(2023, 8, 14),
        maturity_date=date(2033, 8, 14),
        coupon_rate=0.0718,
        frequency=CouponFrequency.SEMI_ANNUAL,
        day_count=DayCountConvention.ACT_365F,
        business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
        calendar=CalendarName.INDIA_NSE,
        stub_type=StubType.SHORT_FIRST,
    )
    market_ytm = MarketData(settlement_date=date(2026, 12, 4), ytm=0.0685)
    market_px = MarketData(settlement_date=date(2026, 12, 4), clean_price=101.706237)

    # Warmup
    for _ in range(50):
        price_bond(term, market_ytm)

    latencies_ytm_us: list[float] = []
    max_parity_err = 0.0
    t0_total = time.perf_counter()
    for _ in range(n_bonds):
        t0 = time.perf_counter()
        res = price_bond(term, market_ytm)
        latencies_ytm_us.append((time.perf_counter() - t0) * 1e6)
        if res.parity_error > max_parity_err:
            max_parity_err = res.parity_error
    total_ytm_s = time.perf_counter() - t0_total

    latencies_solve_us: list[float] = []
    t0_solve = time.perf_counter()
    for _ in range(n_bonds):
        t0 = time.perf_counter()
        price_bond(term, market_px)
        latencies_solve_us.append((time.perf_counter() - t0) * 1e6)
    total_solve_s = time.perf_counter() - t0_solve

    latencies_ytm_us.sort()
    latencies_solve_us.sort()

    def pct(arr: list[float], p: float) -> float:
        return arr[min(len(arr) - 1, int(len(arr) * p))]

    print("=" * 72)
    print(f"BENCHMARK RESULTS (N={n_bonds} 10Y Semi-Annual Bonds, 14 Cash Flows)")
    print("=" * 72)
    print(f"Price-from-YTM Throughput : {n_bonds / total_ytm_s:,.1f} bonds/sec")
    print(
        f"Price-from-YTM Latency    : p50={pct(latencies_ytm_us, 0.50):.1f} us | "
        f"p95={pct(latencies_ytm_us, 0.95):.1f} us | p99={pct(latencies_ytm_us, 0.99):.1f} us"
    )
    print(f"YTM-Solver Throughput     : {n_bonds / total_solve_s:,.1f} bonds/sec")
    print(
        f"YTM-Solver Latency        : p50={pct(latencies_solve_us, 0.50):.1f} us | "
        f"p95={pct(latencies_solve_us, 0.95):.1f} us | p99={pct(latencies_solve_us, 0.99):.1f} us"
    )
    print(f"Max Decimal Parity Error  : {max_parity_err:.3e}")
    print("=" * 72)


if __name__ == "__main__":
    run_benchmark()
