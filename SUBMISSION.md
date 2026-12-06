**Submission Header:** Problem 1 – High-Precision Bond Pricing Engine  
**Candidate Name:** Divyanshi Katiyar  
**Institution & Roll Identifier:** Vellore Institute of Technology (Bhopal Campus) | 23BCE11246  
**GitHub Repository Link:** https://github.com/divyanshi-katiyar/Yubi-Problem-Statement-1.git  
**Target Commit Hash:** Pending final push

---

## 1. Problem Definition
Fixed-income pricing requires deterministic, convention-accurate cash-flow generation across heterogeneous term sheets (fixed, zero-coupon, floating-rate, step-up, and amortizing bonds), exact day-count fractions, business-day adjustments, and numerical root-finding for Yield to Maturity (YTM) and Z-spread. Additionally, primary/secondary market issuance requires modeling Price Elasticity of Demand (PED) to determine market-clearing prices under supply constraints.

## 2. Solution Approach with Use Case
From the user's perspective:
1. Select an institutional preset (e.g., India G-Sec 7.18% 2033, Amortizing Infra Bond, Zero-Coupon Strip) or configure a custom term sheet.
2. Execute deterministic pricing to inspect Clean/Dirty Price, Accrued Interest, YTM, Duration, DV01, Convexity, and 28-digit `Decimal` parity error.
3. Inspect the interactive Cash-Flow & Present-Value Timeline and Price Elasticity Clearing Curve.
4. Run side-by-side yield-shock comparisons and export schedules to CSV.

**Key Trade-Off:** We implemented the core engine in pure Python with Pydantic v2 validation and dual-precision (`float64` + `Decimal` 28-digit parity check) rather than C++/Cython. This prioritizes auditability, zero-build portability, and strict type invariants while achieving >1,450 bonds/sec single-core throughput.

## 3. User Interface Design
The frontend (`src/frontend/`) adopts an institutional research aesthetic: warm ivory (`#FAF8F5`) background, deep navy (`#14213D`) primary accents, forest green (`#1B4332`) clearing indicators, and tabular monospace numbers. It features two data-driven SVG visualizations: (a) a Cash-Flow vs. Present-Value Timeline and (b) a Price Elasticity of Demand & Market-Clearing Curve.

## 4. System Architecture & Technical Approach
- **Domain Layer (`src/domain/`)**: `BondTermSheet`, `MarketData`, `PricingResult`, and `DayCountConvention` / `BusinessDayConvention` / `CalendarName` enums.
- **Core Engine (`src/engine/`)**:
  - `daycount.py`: Exact implementations of `ACT/365F`, `ACT/360`, `ACT/ACT_ISDA`, `ACT/ACT_ICMA`, `30/360_US`, and `30E/360`.
  - `schedule.py`: Backward/forward schedule generation with stub handling (`SHORT_FIRST`, `LONG_FIRST`, `SHORT_LAST`, `LONG_LAST`), step-up coupons, FRNs, and amortization.
  - `pricer.py`: Hybrid Newton-Raphson + bisection YTM solver, Z-spread solver, analytical Macaulay/Modified Duration, Convexity, and bump-and-reprice Effective Duration / DV01.
  - `elasticity.py`: Constant-elasticity demand curve $Q(P) = Q_0 (P/P_0)^{\varepsilon}$ linked to Modified Duration via $\frac{dQ/Q}{dy} = -\varepsilon \cdot D_{\text{mod}}$.

## 5. Invariants, Concurrency & Edge Conditions
Every pricing call and automated test (`tests/`) enforces six non-negotiable invariants:
1. **Clean/Dirty Identity**: $|\text{Dirty} - (\text{Clean} + \text{Accrued})| < 10^{-12}$.
2. **Par-Bond Identity**: On coupon dates with $\text{coupon} = \text{YTM}$, $\text{Clean} = \text{Dirty} = \text{Face Value}$ ($< 10^{-9}$).
3. **Monotonicity & Round-Trip**: $\text{Price}(\text{YTM})$ is strictly decreasing and $\text{YTM}(\text{Price}(y)) = y$ ($< 10^{-10}$).
4. **Day-Count Partitioning**: $\text{DCF}(d_1, d_2) + \text{DCF}(d_2, d_3) = \text{DCF}(d_1, d_3)$.
5. **Amortization Conservation**: Principal redemptions sum to `face_value` (enforced at schema validation).
6. **Decimal Parity**: $|\text{Decimal}_{28}(\text{Dirty}) - \text{Float64}(\text{Dirty})| < 10^{-10}$.

Adversarial tests cover negative yields, settlement after maturity, invalid amortization sums, and leap-year `ACT/ACT_ISDA` splits.

## 6. Empirical Benchmarks & Performance Metrics
Measured on Windows 11, Python 3.13.14, $N = 2,000$ 10Y semi-annual bonds (14 cash flows each):
- **Price-from-YTM**: `1,491.3 bonds/sec` (`p50 = 604.5 us`, `p95 = 1014.7 us`, `p99 = 1299.7 us`).
- **YTM-Solver**: `1,471.6 bonds/sec` (`p50 = 611.7 us`, `p95 = 1056.5 us`, `p99 = 1303.9 us`).
- **Max Decimal Parity Error**: `1.137e-13`.

## 7. Trade-Off Analysis & Scalability Limits
At 10×–100× scale (e.g., 100,000+ bonds/sec), Python's per-call Pydantic validation and `Decimal` parity loop become the primary bottleneck. Remediation: batch-vectorize cash-flow discounting in NumPy/Cython, cache static schedules by `bond_id`, and run `Decimal` parity checks via sampling in production.

## 8. AI Assistance Audit Log (Mandatory)
- **Tools Used**: Antigravity AI coding assistant (Gemini).
- **Identified & Corrected Mistake**: During initial design, `npm` was blocked by Windows PowerShell execution policy; rather than forcing workarounds, we pivoted to a zero-build FastAPI + vanilla SVG/JS frontend, eliminating Node build complexity and ensuring deterministic Docker execution.
