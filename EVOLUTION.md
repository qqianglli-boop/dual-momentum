# Evolution Journal — 演进日志

> 30+ iterations of a dual momentum strategy, documented in chronological order. Every dead end, breakthrough, and lesson preserved.

---

## Phase 1: Foundation (Aug 2025)

### v01 — Stock Pool from ETF Holdings
**Date**: 2025-08-10
**Goal**: Build a systematic stock universe.

**Approach**: Use A-share ETF holdings data to identify industry leaders. A stock held by more ETFs = stronger institutional endorsement.

**Key challenges solved**:
- `akshare` API version churn — function names changed between versions, requiring runtime detection
- Network instability — introduced `@retry_on_network_error` decorator with exponential backoff
- Data quality — some ETFs return malformed holdings data; built per-ETF `try/except` isolation

**Output**: `industry_leader_stock_pool.csv` (~130 stocks across all industries)

---

### v02 — Backtest Pipeline
**Date**: 2025-08-10
**Goal**: Run a complete backtest of the momentum + inverse-vol strategy.

**What worked**: Weekly rebalancing with commission and stamp duty modeling produced realistic results. The strategy showed positive expectancy on the ETF-based pool.

---

### v03 — Parameter Optimization
**Date**: 2025-08-11
**Goal**: Find optimal parameters through grid search.

**Parameters tested**: Momentum lookback (4/6/8/12 weeks), position count (3/5/6/8/10), volatility window (13/26/52 weeks).

**Key insight**: Performance was stable across a wide range — this was our first encounter with the "parameter plateau" phenomenon. The final choice (6-week momentum, 6 positions, 26-week volatility) was selected for robustness, not optimization.

---

## Phase 2: Production-Ready (Aug-Sep 2025)

### v33 — Trading Plan Generator
**Date**: 2025-08-11
**Goal**: Transform abstract weight signals into executable trade instructions.

**Innovation**: Added interactive user input — "Enter your total capital" → engine fetches latest prices → outputs exact share counts (rounded to 100-share lots) with remaining cash.

**Critical discovery during this phase**:
> *"Never use 复权 (adjusted) prices for actual trade execution. Adjusted prices are for backtesting — real trading needs real-time, unadjusted market quotes."*

This led to switching from `ak.stock_zh_a_spot_em()` (downloads entire market) to `ak.stock_bid_ask_em()` (per-symbol real-time quotes). **Business logic correctness > technical convenience.**

---

### v05 — Pool Optimization: The Survivorship Bias Discovery
**Date**: 2025-08-14
**Goal**: Can we beat the ETF-based pool with a purely quantitative screening approach?

**The experiment**: 
1. Build a "full market" universe (~2000+ A-shares)
2. Compute multi-period "strategy fitness scores" for every stock
3. Select top-N by fitness → backtest vs ETF pool

**The result**:

| Pool | Annual Return | Max Drawdown |
|------|:---:|:---:|
| ETF-130 (baseline) | +24.10% | -41.95% |
| Pure technical screening | -10.63% | -87.94% |

**The revelation**: Pure technical screening is textbook **survivorship bias** — it selects stocks that "happened to look good" historically, many of which subsequently collapsed. The ETF pool's seemingly simple "held by many ETFs" criterion embeds powerful unquantified fundamental factors (liquidity, quality, institutional endorsement).

**This was the single most valuable finding of the entire project.**

**Methodology born from this failure**:
- **"Hard filter + soft ranking"**: Max drawdown = absolute gate; Calmar ratio = rank within survivors
- **"T-1 month data isolation"**: Exclude recent data when computing long-term quality factors
- **"Fundamentals as soil, momentum as growth"**: Without quality soil, you're picking weeds

---

### v07 — Production Release
**Date**: 2025-08-31
**Goal**: Stable, documented, production-ready version.

**Features**:
- Automated source code backup on each run
- Parameter snapshot saved alongside output
- Timestamped output directories for full reproducibility
- High-price stock filter (removed stocks > ¥167 to avoid concentration risk)

---

## Phase 3: Structural Refactoring (Sep 2025)

### v34 — Engineering Refactor
**Date**: 2025-09
**Goal**: Transform the monolithic script into a modular, maintainable system.

**Before**: One giant `run_real_time_decision()` function with all logic intertwined.

**After**:
```
prepare_data()           → Load pool, download prices
generate_strategy_signals() → Compute momentum + weights
run_backtest()           → Simulate historical trading
generate_trade_plan()    → Output actionable trade instructions
```

**Lesson**: "The right time to refactor is when the logic is stable but the structure is becoming a barrier to iteration. Not before, not never."

---

## Phase 4: Advanced Exploration (Sep 2025 - Jan 2026)

### v35 — Data Migration to Baostock
**Date**: 2025-11-16
**Goal**: Cross-validate with an alternative data source.

Migrated from `akshare` (primary) to `baostock` (validation). Performance metrics were consistent across data sources — confirming the strategy wasn't data-source dependent.

---

### Factor Regression Analysis
**Date**: 2025-09-04
**Goal**: Understand which factors actually drive returns.

Ran regression analysis on momentum factor performance across market regimes. Confirmed that momentum works best in trending markets and degrades in choppy/sideways conditions — validating the need for a market regime filter.

---

### HMM Market Regime Detection
**Date**: 2025-10-07
**Goal**: Automatically identify market states to modulate strategy aggressiveness.

Built a 4-state Hidden Markov Model identifying: 🐂 Bull, 🐢 Slow Bull, 🐻 Bear Drift, 💀 Crash. The model successfully captured regime transitions, but integrating it into real-time trading signals proved challenging due to the lag between state detection and confirmation.

---

### Kelly Ratio Integration
**Date**: 2025-09-20
**Goal**: Optimize position sizing beyond inverse-vol weighting.

Tested full-Kelly and half-Kelly position sizing. Conclusion: half-Kelly provided better risk-adjusted returns than inverse-vol weighting alone, but the improvement was marginal (<2% annualized) — not worth the added complexity for a production system.

---

## Phase 5: Convergence/Breakthrough Hybrid (Feb-Apr 2026)

### v4.5-v7.0 — Dual-Mode Strategy
**Date**: 2026-02 ~ 2026-04
**Goal**: Evolve from pure momentum to a dual-mode system.

**Innovation**: Two trading modes based on position maturity:

| Mode | Condition | Risk Management |
|------|-----------|----------------|
| **Incubation** | Just entered | Hard stop at Low₂₀; forced exit if <10% return in 10 days |
| **Trend-Following** | Return >10% or P/L ratio >2 | Trailing stop (highest - 2.5×ATR₂₀) |

**Key additions**:
- **Cooling period** (20 days): Sold stocks enter a blacklist to prevent immediate re-entry
- **Nirvana threshold**: If a stock rebounds 10% above exit price, it's treated as a shakeout → immediate re-entry
- **Adaptive ATR stop**: K = K_base × (1 + α × ER), where ER (Efficiency Ratio) measures trend strength — stronger trends get wider stops

---

## Summary: The Arc of Discovery

```
ETF Pool  ──→  Backtest  ──→  Optimize  ──→  Production
   │                                   
   └──→  "Can we do better?" ──→  Pure Technical Screening ──→  FAILS
                                                                   │
                                                    "Survivorship Bias!"
                                                                   │
   ┌──────────────────────────────────────────────────────────────┘
   │
   ├──→  Hard Filter + Soft Ranking
   ├──→  T-1 Data Isolation
   ├──→  Parameter Plateau Theory
   │
   └──→  Structural Refactoring ──→  Advanced Exploration ──→  Convergence/Breakthrough Hybrid
```

**The meta-lesson**: The most valuable discoveries don't come from successes — they come from carefully documented failures. If we hadn't run the pure technical screening experiment and preserved its catastrophic results, we would never have formulated the "fundamentals as soil" principle.

---

*30+ iterations · 10 months · AI-assisted development · Every dead end preserved*
