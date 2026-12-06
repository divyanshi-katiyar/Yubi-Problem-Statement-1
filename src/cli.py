"""One-command CLI runner for sample evaluation, invariant checks, and API server."""

from __future__ import annotations

import argparse
from datetime import date
import json

from src.domain.conventions import (
    BusinessDayConvention,
    CalendarName,
    CouponFrequency,
    DayCountConvention,
    StubType,
)
from src.domain.models import BondTermSheet, MarketData
from src.engine.elasticity import ElasticityInput, analyze_price_elasticity
from src.engine.pricer import price_bond


def run_demo() -> None:
    print("=" * 72)
    print("YUBI HIGH-PRECISION BOND PRICING ENGINE — END-TO-END EVALUATION")
    print("=" * 72)

    term = BondTermSheet(
        bond_id="IN0020230085",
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
    market = MarketData(
        settlement_date=date(2026, 12, 4),
        ytm=0.0685,
    )

    res = price_bond(term, market)
    print(f"Bond ID          : {res.bond_id}")
    print(f"Settlement Date  : {res.settlement_date}")
    print(f"Clean Price      : {res.clean_price:.6f}")
    print(f"Accrued Interest : {res.accrued_interest:.6f}")
    print(f"Dirty Price      : {res.dirty_price:.6f}")
    print(f"YTM              : {res.ytm * 100:.4f}%")
    print(f"Modified Dur.    : {res.modified_duration:.6f}")
    print(f"Effective Dur.   : {res.effective_duration:.6f}")
    print(f"DV01             : {res.dv01:.6f}")
    print(f"Convexity        : {res.convexity:.6f}")
    print(f"Decimal Parity   : {res.parity_error:.3e}")
    print(f"Future Periods   : {len(res.cash_flows)}")

    ped = analyze_price_elasticity(
        ElasticityInput(
            reference_price=res.clean_price,
            reference_demand=1250.0,
            elasticity_coeff=-1.8,
            modified_duration=res.modified_duration,
            target_supply=1000.0,
        )
    )
    print("-" * 72)
    print(f"Clearing Price   : {ped.clearing_price:.6f}")
    print(f"Yield Semi-Elast.: +{ped.yield_semi_elasticity:.3f}% demand per +100 bps")
    print(f"Oversubscription : {ped.oversubscription_ratio:.2f}x")
    print("=" * 72)


def main() -> None:
    parser = argparse.ArgumentParser(description="Yubi Bond Pricing Engine CLI")
    parser.add_argument("--demo", action="store_true", help="Run sample evaluation")
    parser.add_argument("--serve", action="store_true", help="Start FastAPI web workbench")
    parser.add_argument("--port", type=int, default=8000, help="Server port")
    args = parser.parse_args()

    if args.serve:
        import uvicorn
        uvicorn.run("src.api.app:app", host="0.0.0.0", port=args.port, reload=False)
    else:
        run_demo()


if __name__ == "__main__":
    main()
