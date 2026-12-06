"""FastAPI backend serving the Bond Pricing Engine API and institutional frontend."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.domain.models import BondTermSheet, MarketData, PricingResult
from src.engine.elasticity import ElasticityInput, ElasticityResult, analyze_price_elasticity
from src.engine.pricer import price_bond

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(
    title="Yubi High-Precision Bond Pricing Engine",
    version="1.0.0",
    description="Deterministic, convention-aware fixed-income pricing and elasticity engine.",
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


class PriceRequest(BaseModel):
    term_sheet: BondTermSheet
    market_data: MarketData


class CompareRequest(BaseModel):
    base: PriceRequest
    shocked: PriceRequest


@app.get("/")
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend not found")
    return FileResponse(str(index_path))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine": "yubi-bond-pricer-v1"}


@app.post("/api/price", response_model=PricingResult)
def api_price_bond(req: PriceRequest) -> PricingResult:
    try:
        return price_bond(req.term_sheet, req.market_data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/elasticity", response_model=ElasticityResult)
def api_elasticity(req: ElasticityInput) -> ElasticityResult:
    try:
        return analyze_price_elasticity(req)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/compare")
def api_compare(req: CompareRequest) -> dict[str, Any]:
    try:
        res_base = price_bond(req.base.term_sheet, req.base.market_data)
        res_shocked = price_bond(req.shocked.term_sheet, req.shocked.market_data)
        return {
            "base": res_base,
            "shocked": res_shocked,
            "delta_clean_price": res_shocked.clean_price - res_base.clean_price,
            "delta_dirty_price": res_shocked.dirty_price - res_base.dirty_price,
            "delta_ytm_bps": (res_shocked.ytm - res_base.ytm) * 10_000.0,
            "delta_dv01": res_shocked.dv01 - res_base.dv01,
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/presets")
def api_presets() -> list[dict[str, Any]]:
    return [
        {
            "name": "India G-Sec 7.18% 2033 (ACT/365F)",
            "term_sheet": {
                "bond_id": "IN0020230085",
                "face_value": 100.0,
                "issue_date": "2023-08-14",
                "maturity_date": "2033-08-14",
                "coupon_rate": 0.0718,
                "frequency": 2,
                "day_count": "ACT/365F",
                "business_day_convention": "MODIFIED_FOLLOWING",
                "calendar": "INDIA_NSE",
                "stub_type": "SHORT_FIRST",
            },
            "market_data": {
                "settlement_date": "2026-12-04",
                "ytm": 0.0685,
                "benchmark_index_rate": 0.065,
            },
        },
        {
            "name": "Amortizing Infra Bond 8.40% (30/360 US)",
            "term_sheet": {
                "bond_id": "YUBI-INFRA-2030",
                "face_value": 1000.0,
                "issue_date": "2025-01-15",
                "maturity_date": "2030-01-15",
                "coupon_rate": 0.084,
                "frequency": 2,
                "day_count": "30/360_US",
                "business_day_convention": "FOLLOWING",
                "calendar": "INDIA_NSE",
                "stub_type": "NONE",
                "amortization_schedule": [
                    {"payment_date": "2028-01-15", "principal_fraction": 0.30},
                    {"payment_date": "2029-01-15", "principal_fraction": 0.30},
                    {"payment_date": "2030-01-15", "principal_fraction": 0.40},
                ],
            },
            "market_data": {
                "settlement_date": "2026-12-04",
                "ytm": 0.081,
                "benchmark_index_rate": 0.065,
            },
        },
        {
            "name": "Zero-Coupon Sovereign Strip 2031",
            "term_sheet": {
                "bond_id": "STRIP-2031",
                "face_value": 100.0,
                "issue_date": "2024-06-01",
                "maturity_date": "2031-06-01",
                "coupon_rate": 0.0,
                "frequency": 0,
                "day_count": "ACT/ACT_ISDA",
                "business_day_convention": "UNADJUSTED",
                "calendar": "TARGET",
                "stub_type": "NONE",
            },
            "market_data": {
                "settlement_date": "2026-12-04",
                "ytm": 0.064,
                "benchmark_index_rate": 0.065,
            },
        },
    ]
