# Yubi Engineering Campus Challenge — Problem 1: High-Precision Bond Pricing Engine

A deterministic, convention-aware fixed-income pricing engine with 28-digit `Decimal` numerical parity verification, risk sensitivities (Duration, Effective Duration, DV01, Convexity), Z-spread solving, and Price Elasticity of Demand (PED) market-clearing analysis.

## Architecture

```
yubi-challenge/
├── src/
│   ├── domain/       # Pydantic v2 term-sheet models, calendars, day-count & stub enums
│   ├── engine/       # Day-count fractions, schedule generator, pricer/solvers, elasticity
│   ├── api/          # FastAPI REST service & static workbench server
│   ├── frontend/     # Institutional fixed-income workbench (HTML/CSS/SVG)
│   └── cli.py        # One-command CLI demo & server launcher
├── tests/            # Unit, invariant, and adversarial test suites (17 tests)
├── benchmarks/       # Reproducible latency & throughput benchmark suite
├── Dockerfile
├── Makefile
├── pyproject.toml
└── requirements.txt
```

## Execution Flow

1. **Term-Sheet Validation**: `BondTermSheet` validates issue/maturity dates, zero-coupon constraints, and amortization conservation (`sum(principal_fraction) == 1.0`).
2. **Schedule Generation**: `generate_schedule` constructs unadjusted coupon dates (supporting `SHORT_FIRST`, `LONG_FIRST`, `SHORT_LAST`, `LONG_LAST`), applies business-day adjustments (`INDIA_NSE`, `TARGET`, `US_SIFMA`), and computes exact day-count fractions (`ACT/365F`, `ACT/360`, `ACT/ACT_ICMA`, `ACT/ACT_ISDA`, `30/360_US`, `30E/360`).
3. **Pricing & Solvers**: `price_bond` computes accrued interest (including ex-dividend windows), dirty/clean prices, YTM (hybrid Newton-Raphson + bisection fallback), Z-spread, and risk sensitivities, then verifies `|Decimal_dirty - Float64_dirty| < 1e-10`.
4. **Elasticity**: `analyze_price_elasticity` links Modified Duration to demand elasticity ($\frac{dQ/Q}{dy} = -\varepsilon \cdot D_{\text{mod}}$) and solves for the market-clearing price.

## Quick Start (One-Command Execution)

### Install Dependencies
```bash
pip install -r requirements.txt
```

### Run End-to-End Sample Evaluation
```bash
python -m src.cli --demo
```
Or via `make run`.

### Launch Interactive Web Workbench
```bash
python -m src.cli --serve --port 8000
```
Open `http://localhost:8000` in your browser.

### Run Automated Tests
```bash
python -m pytest -v
```

### Run Benchmarks
```bash
python -m benchmarks.run_benchmarks
```

## Known Limitations
- Holiday calendars use deterministic fixed-date rules and weekend checks; lunar/moveable holidays (e.g., Diwali, Good Friday) are not dynamically tabulated.
- Zero-curve discounting uses linear interpolation with flat extrapolation on tenor points.
