"""Adversarial, boundary, and API validation tests."""

from datetime import date
from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from src.api.app import app
from src.domain.conventions import CouponFrequency, DayCountConvention
from src.domain.models import AmortizationEntry, BondTermSheet, MarketData
from src.engine.pricer import price_bond


def test_negative_yield_pricing() -> None:
    """Engine must handle negative yields cleanly without domain errors."""
    term = BondTermSheet(
        bond_id="NEG-YLD",
        face_value=100.0,
        issue_date=date(2024, 1, 1),
        maturity_date=date(2029, 1, 1),
        coupon_rate=0.01,
        frequency=CouponFrequency.ANNUAL,
        day_count=DayCountConvention.ACT_365F,
    )
    res = price_bond(term, MarketData(settlement_date=date(2025, 1, 1), ytm=-0.005))
    assert res.clean_price > 100.0
    assert res.parity_error < 1e-10


def test_reject_settlement_after_maturity() -> None:
    term = BondTermSheet(
        bond_id="EXP-01",
        face_value=100.0,
        issue_date=date(2020, 1, 1),
        maturity_date=date(2025, 1, 1),
        coupon_rate=0.05,
    )
    with pytest.raises(ValueError, match="settlement_date"):
        price_bond(term, MarketData(settlement_date=date(2025, 1, 1), ytm=0.05))


def test_reject_invalid_amortization_sum() -> None:
    with pytest.raises(ValidationError, match="sum to 1.0"):
        BondTermSheet(
            bond_id="BAD-AMORT",
            face_value=100.0,
            issue_date=date(2025, 1, 1),
            maturity_date=date(2027, 1, 1),
            amortization_schedule=[
                AmortizationEntry(payment_date=date(2026, 1, 1), principal_fraction=0.5),
                AmortizationEntry(payment_date=date(2027, 1, 1), principal_fraction=0.4),
            ],
        )


def test_api_price_and_health() -> None:
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    presets = client.get("/api/presets").json()
    assert len(presets) >= 3
    resp = client.post(
        "/api/price",
        json={"term_sheet": presets[0]["term_sheet"], "market_data": presets[0]["market_data"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["parity_error"] < 1e-10
