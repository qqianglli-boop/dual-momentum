# Dual Momentum Strategy · 股票双重动量策略

[English](#english) | [中文](#中文)

> A 10-year evolution of a dual momentum + volatility-weighted stock strategy for the A-share market — from a rough idea to a production-grade decision engine, with every dead end and breakthrough documented.
>
> 一个 A 股双重动量 + 波动率倒数加权策略的十年演进历程——从粗糙想法到生产级决策引擎，每一次死胡同和突破都被记录。

---

## English

### The Strategy

A systematic weekly trading strategy for the A-share market:

1. **Stock Universe**: ~130 industry-leading stocks selected by ETF institutional ownership (a proxy for quality + liquidity)
2. **Momentum Screening**: Rank stocks by 6-week cumulative return; select top N (typically 6)
3. **Risk-Weighted Allocation**: Allocate capital inversely proportional to 26-week return volatility
4. **Weekly Rebalancing**: Every Friday, recalculate and rebalance

```
Signal = Momentum(6W)  ⟶  Top-6 stocks
Weight = 1 / Volatility(26W)  ⟶  Inverse-vol weighting
Trade  = Target Shares = (Total × Weight) / Price  ⟶  Round to 100-share lots
```

### Why This Matters (For FDE / AI×Industry)

This project is not about the strategy returns — and certainly not an endorsement to trade it. **While the dual momentum strategy has shown respectable long-term annualized returns on the institutionally-endorsed stock universe, its drawdowns are severe and should not be underestimated.** This project exists to document the journey of quantifying trading decisions with AI assistance and the insights gained along the way.

It's a **case study in iterative, AI-assisted quantitative research**:

- **30+ iterations** across 10 months, each documented with a markdown summary
- **Every dead end is preserved** — failed approaches (pure technical screening = survivorship bias) are as valuable as successes
- **The methodology emerged from the process**: "hard filter + soft ranking", "T-1 data isolation", "parameter plateau not parameter peak"
- **AI as research partner**: All code generated via iterative prompting with Claude/Gemini, demonstrating AI-assisted development at production scale

### Evolution Highlights

| Milestone | Version | What Was Learned |
|-----------|---------|-----------------|
| Stock pool from ETF holdings | v01 | ETF ownership = institutional quality proxy |
| Backtest pipeline | v02 | Weekly rebalancing, commission modeling |
| Parameter optimization | v03 | Grid search over lookback periods, position counts |
| **Trading plan generator** | v33 | User inputs total capital → outputs exact share counts |
| Pool optimization research | v05 | **Discovered: pure technical screening = survivorship bias trap** |
| **Hard filter + soft ranking** | v05 | Max drawdown = hard gate; Calmar ratio = soft rank |
| **T-1 data isolation** | v05 | Exclude recent 1-month data when computing long-term factors |
| Refactored production engine | v34 | Structured modules: data → signals → backtest → trade plan |
| Data migration to baostock | v35 | Cross-data-source validation |
| Convergence/breakthrough hybrid | v4.5-v7.0 | Dual-mode: incubation vs trend-following |

### Key Design Principles (Hard-Won)

1. **Parameter Plateau, Not Parameter Peak**: Optimize for broad parameter ranges that all work well, not a single "best" combination that's overfit
2. **Hard Filter + Soft Ranking**: Use absolute thresholds (max drawdown) as gates; use relative metrics (Calmar ratio) for ranking within survivors
3. **T-1 Month Data Isolation**: When computing long-term factors, exclude the most recent month to prevent short-term momentum from "predicting" long-term characteristics
4. **Fundamentals as Soil, Momentum as Growth**: Technical screening alone leads to survivorship bias. A fundamentals-based universe (ETF holdings) provides the soil where momentum can work

### File Structure

```
dual-momentum-strategy/
├── README.md                    # This file
├── EVOLUTION.md                 # Full evolution journal (30+ iterations)
├── METHODOLOGY.md               # Formulas, parameters, design principles
├── code/
│   ├── v01_stock_pool_builder.py    # Where it started: ETF-based stock universe
│   └── v34_decision_engine.py       # Where it landed: production-grade engine
└── .gitignore
```

### Quick Start

```bash
# Install dependencies
pip install pandas numpy akshare

# Run the decision engine with your stock pool
python code/v34_decision_engine.py
```

The engine will:
1. Load your stock pool CSV
2. Download weekly price data (parallel)
3. Run full backtest and print performance metrics
4. Generate current-week trading signals
5. Prompt for your total capital → output exact trade plan (shares to buy/sell)

---

## 中文

### 策略概述

一个系统化的 A 股周度交易策略：

1. **股票池**：以 ETF 机构持仓数量筛选的 ~130 只行业龙头（质量 + 流动性的代理变量）
2. **动量筛选**：按 6 周累计收益率排名，选取前 N 只（通常 6 只）
3. **波动率倒数加权**：按 26 周收益率波动率的倒数分配资金
4. **周度调仓**：每周五重新计算并再平衡

### 为什么这个项目重要（对 FDE / AI×产业）

这个项目的价值不在策略收益率，也绝非推荐使用该策略。**双重动量策略在机构认可股票池上的长期年化表现是可观的，但策略本身的回撤也是非常厉害的！** 本项目无意引导使用本策略，核心在于展示在 AI 辅助下，将交易决策进行量化、系统化的完整历程及从中得到的相关启示。

- **30+ 次迭代**，跨越 10 个月，每次都有 markdown 总结文档
- **所有死胡同都被保留**——失败的路径（纯技术筛选 = 幸存者偏差）和成功的路径同样有价值
- **方法论从过程中涌现**："硬过滤 + 软排序"、"T-1 月数据隔离"、"参数平原而非参数针尖"
- **AI 作为研究伙伴**：所有代码通过与 Claude/Gemini 的迭代对话生成，展示了 AI 辅助开发的生产级实践

### 演进里程碑

| 里程碑 | 版本 | 核心发现 |
|--------|------|---------|
| ETF 持仓构建股票池 | v01 | ETF 持仓 = 机构质量代理 |
| 回测流水线跑通 | v02 | 周度调仓、佣金建模 |
| 参数优化 | v03 | 动量周期/持仓数网格搜索 |
| **交易计划生成器** | v33 | 输入总市值 → 输出精确手数 |
| 股票池优化研究 | v05 | **发现：纯技术筛选 = 幸存者偏差陷阱** |
| **硬过滤 + 软排序** | v05 | 最大回撤 = 硬门槛；卡尔玛比率 = 软排序 |
| **T-1 数据隔离** | v05 | 计算长期因子时排除最近 1 个月 |
| 结构化重构 | v34 | 模块化：数据→信号→回测→交易计划 |
| baostock 数据迁移 | v35 | 跨数据源交叉验证 |
| 收敛/突破混合策略 | v4.5-v7.0 | 双模态：孵化期 vs 趋势跟踪 |

### 核心设计原则（来之不易）

1. **参数平原，而非参数针尖**：寻找宽参数范围都稳定的"平原"，而非历史上最优的"针尖"
2. **硬过滤 + 软排序**：绝对阈值（最大回撤）做门槛，相对指标（卡尔玛比率）在幸存者中排序
3. **T-1 月数据隔离**：计算长期因子时排除最近 1 个月，防止短期动量"预测"长期特征
4. **基本面是土壤，动量是生长**：纯技术筛选导致幸存者偏差，基本面底座（ETF 持仓）提供动量的生存土壤

---

## License

MIT

---

*Project started: 2025-08 · Open-sourced: 2026-05-29*
*30+ iterations · AI-assisted development · Every dead end documented*
