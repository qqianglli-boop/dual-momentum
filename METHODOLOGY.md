# Methodology — 方法论

> Core formulas, final parameters, and design principles distilled from 30+ iterations.

---

## Core Formulas

### Momentum Signal

```
6-Week Cumulative Return = (Close_this_week / Close_6_weeks_ago) - 1
Annualized Return = Momentum × (52 / 6)
```

### Position Weighting (Inverse Volatility)

```
Volatility = StdDev(26-week returns) × sqrt(52)    # Annualized
Weight_i   = (1 / Volatility_i) / Σ(1 / Volatility_j)    # Normalized
```

### Trade Plan Generator

```
Target_Value  = Total_Capital × Weight
Target_Shares = floor(Target_Value / Latest_Price / 100) × 100
Remaining_Cash = Total_Capital - Σ(Actual_Shares × Price)
```

---

## Final Parameters (v33-v35)

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| Momentum period | 6 weeks | Mid-term momentum window; captures trends without overreacting to noise |
| Target holdings | 6 stocks | Sufficient diversification; manageable tracking |
| Volatility period | 26 weeks | Half-year window; stable volatility estimate |
| Min annualized return | 2% | Filters out dead/range-bound stocks |
| Rebalancing frequency | Weekly (Friday) | Weekly rebalance; A-share standard |
| Lot size | 100 shares | A-share standard |
| Commission | 0.03% | Brokerage fee |
| Stamp duty | 0.1% (sell only) | A-share regulatory |

---

## Stock Universe Construction

### Why ETF Holdings?

"ETF institutional ownership" serves as a **composite quality proxy**:

| Aspect | Signal |
|--------|--------|
| **Liquidity** | ETFs only hold liquid, tradable stocks |
| **Quality** | Index inclusion implies minimum fundamentals |
| **Institutional endorsement** | Professional fund managers' collective judgment |
| **Survivorship** | Stocks that stay in indices tend to be established businesses |

### Construction Method

1. Fetch all A-share equity ETFs and their holdings
2. Count how many ETFs hold each stock
3. Filter stocks held by ≥10 ETFs
4. Within each industry, select top 1-2 by ETF count
5. Final pool: ~130 stocks across all industries

---

## Key Design Principles

### 1. Hard Filter + Soft Ranking

**The problem**: Using a single composite score conflates "should not be in the pool at all" with "in the pool but not the best."

**The solution**: Separate gating from ranking.

| Role | Metric | Logic |
|------|--------|-------|
| **Hard Filter** (Gate) | Max Drawdown | Absolute threshold — if drawdown exceeds X%, the stock is excluded regardless of other metrics |
| **Soft Ranking** (Sort) | Calmar Ratio | Relative ranking — among survivors, prefer higher return-per-unit-drawdown |

**Why it matters**: This prevents a stock with great momentum but catastrophic tail risk from sneaking into the portfolio.

### 2. T-1 Month Data Isolation

**The problem**: When computing long-term quality factors (e.g., 3-year Calmar ratio), the most recent month's price action is dominated by short-term momentum — using it to "predict" long-term quality creates circular reasoning.

**The solution**: Exclude the most recent 1 month of data when calculating long-term factors.

**Industry precedent**: This is standard practice at top quantitative firms (e.g., High-Flyer/幻方).

### 3. Parameter Plateau, Not Parameter Peak

**The problem**: Grid-searching for a single "optimal" parameter set (e.g., 6-week momentum, 6 positions) almost certainly overfits to historical data.

**The solution**: Look for **parameter plateaus** — broad ranges where performance is consistently good — rather than narrow peaks.

**Test**: If changing momentum period from 6 to 8 weeks or positions from 5 to 7 doesn't materially change results, you're on a plateau. If only 6/6 works, you're on a needle.

### 4. Survivorship Bias Awareness

**The discovered trap**: Screening purely on historical price behavior (momentum fitness scores) selects for stocks that "happened to work well in the past" — many of which subsequently crashed. This is textbook survivorship bias.

**The fix**: Use a fundamentals-anchored universe (ETF holdings) as the base pool. Technical screening operates *within* this quality-filtered universe, not as the primary filter.

**The metaphor**: Fundamentals provide the soil; momentum is the growth. Without good soil, you're just picking weeds that happened to grow tall last season.

---

## Performance Evaluation Metrics

| Priority | Metric | Purpose |
|:---:|--------|---------|
| 🥇 | **Calmar Ratio** | "Cost-effectiveness" of trend — return per unit of drawdown risk |
| 🥇 | **Max Drawdown** | Absolute risk floor — non-negotiable |
| 🥇 | **1st-Order Autocorrelation** | Validates that momentum effect actually exists for this stock |
| 🥇 | **Skewness** | Identifies black-swan risk — "small gains, one catastrophic loss" pattern |
| 🥈 | Sharpe Ratio | Classic risk-adjusted return |
| 🥈 | Annualized StdDev | Controls overall volatility |

---

## Lessons from Failed Paths

| Failed Approach | Why It Failed | Lesson |
|-----------------|---------------|--------|
| Pure technical screening (全市场海选) | Survivorship bias — selected stocks that "looked good" historically but collapsed | **Fundamentals-anchored universe is non-negotiable** |
| Industry momentum pool | Industry-level momentum is unstable in A-shares | Sector rotation ≠ stock momentum |
| Vectorized momentum acceleration | Implementation bugs in complex vector calculations | **Test edge cases thoroughly before scaling complexity** |
| Real-time price from spot market (全市场下载) | Downloading entire market for 6 prices is wasteful | **Fetch only what you need** |
| Using adjusted prices for trade signals | Adjusted prices ≠ actual market prices | **Business logic correctness > technical convenience** |

---

*Distilled from 30+ iteration summaries across 10 months of AI-assisted development.*
