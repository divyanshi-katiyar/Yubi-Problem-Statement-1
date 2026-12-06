"""Price Elasticity of Demand (PED) & primary/secondary market clearing model for fixed income."""

from __future__ import annotations

import math
from pydantic import BaseModel, Field


class ElasticityInput(BaseModel):
    reference_price: float = Field(..., gt=0.0, description="Reference clean/dirty price P0")
    reference_demand: float = Field(..., gt=0.0, description="Reference demand Q0 (e.g. INR Crores or USD Millions)")
    elasticity_coeff: float = Field(
        default=-1.8,
        lt=0.0,
        ge=-20.0,
        description="Price elasticity of demand (negative for normal downward-sloping demand)",
    )
    modified_duration: float = Field(..., ge=0.0, description="Bond Modified Duration for yield-demand sensitivity")
    target_supply: float = Field(..., gt=0.0, description="Target issue size / supply Q_supply")


class ElasticityCurvePoint(BaseModel):
    price: float
    demand: float
    revenue: float
    excess_demand: float


class ElasticityResult(BaseModel):
    reference_price: float
    reference_demand: float
    elasticity_coeff: float
    yield_semi_elasticity: float = Field(description="% change in demand per +100 bps yield move")
    clearing_price: float = Field(description="Price where Q(P) == target_supply")
    demand_at_reference: float
    oversubscription_ratio: float
    curve: list[ElasticityCurvePoint]


def analyze_price_elasticity(inp: ElasticityInput) -> ElasticityResult:
    """Compute demand curve, yield-demand sensitivity, and market-clearing price."""
    p0 = inp.reference_price
    q0 = inp.reference_demand
    eps = inp.elasticity_coeff

    # Q(P) = Q0 * (P / P0)^eps  =>  P_clear = P0 * (Q_supply / Q0)^(1 / eps)
    clearing_price = p0 * math.pow(inp.target_supply / q0, 1.0 / eps)

    # dQ/Q / dy = -eps * D_mod (for +1% = +100 bps yield increase)
    yield_semi_elasticity = -eps * inp.modified_duration

    curve: list[ElasticityCurvePoint] = []
    for step in range(-10, 11):
        p = p0 * (1.0 + step * 0.01)
        q = q0 * math.pow(p / p0, eps)
        curve.append(
            ElasticityCurvePoint(
                price=round(p, 4),
                demand=round(q, 4),
                revenue=round(p * q, 4),
                excess_demand=round(q - inp.target_supply, 4),
            )
        )

    return ElasticityResult(
        reference_price=p0,
        reference_demand=q0,
        elasticity_coeff=eps,
        yield_semi_elasticity=yield_semi_elasticity,
        clearing_price=clearing_price,
        demand_at_reference=q0,
        oversubscription_ratio=q0 / inp.target_supply,
        curve=curve,
    )
