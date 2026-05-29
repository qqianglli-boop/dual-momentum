# -*- coding: utf-8 -*-
"""
实盘决策辅助程序 - v34.1 (重构修正版)

版本更新说明 (v34.1):
1.  修正v34版本中回测函数 run_backtest 的逻辑，完整恢复了原版详细的持仓
    快照（position_snapshot）生成功能。
2.  确保程序能够正确生成包含详细持仓信息的 `positions.csv` 文件，功能
    与原始版本完全一致。
"""
import pandas as pd
import numpy as np
from datetime import datetime, date, timedelta
import os
import sys
import shutil  # 用于文件复制
import akshare as ak
from concurrent.futures import ThreadPoolExecutor, as_completed

# --- 0. 版本号 ---
CODE_VERSION = "v34.1_refactored"

# --- 1. 策略参数配置 ---
PARAMS = {
    "START_DATE_FOR_DATA": ("数据获取起始日期", "20150101"),
    "INITIAL_CAPITAL": ("初始资金", 1_000_000),
    "LOOKBACK_PERIOD_WEEKS": ("动量计算周期（周）", 6), 
    "TARGET_HOLDING_COUNT": ("目标最大持仓数", 6), 
    "VOLATILITY_LOOKBACK_WEEKS": ("波动率计算周期（周）", 26),
    "STRATEGY_RULE": ("核心规则", "动量+波动率倒数加权(v34核心)"),
    "MIN_ANNUALIZED_RETURN_THRESHOLD": ("最低年化收益率门槛", 0.02),
    "COMMISSION_RATE": ("佣金费率", 0.0003),
    "STAMP_DUTY_RATE": ("印花税率", 0.001),
    "MIN_COMMISSION": ("最低佣金", 5),
    "LOT_SIZE": ("每手股数", 100),
    "RISK_FREE_RATE": ("无风险利率（用于夏普比率）", 0.02),
}

# --- 2. 辅助类与函数 ---

class Tee(object):
    """
    一个辅助类，用于将print的输出同时重定向到多个流（如屏幕和文件）。
    """
    def __init__(self, *files):
        self.files = files
    def write(self, obj):
        for f in self.files:
            f.write(obj)
            f.flush()
    def flush(self):
        for f in self.files:
            f.flush()

def calculate_performance_metrics(equity_curve_df, initial_capital, risk_free_rate, period_name="全周期"):
    """
    计算并打印策略的各项绩效指标。
    """
    print(f"\n--- {period_name}绩效报告 ---")
    if len(equity_curve_df) < 2: 
        print("  - 数据不足，无法计算绩效。")
        return
    returns = equity_curve_df['Total_Value'].pct_change().dropna()
    if returns.empty:
        print("  - 无有效收益率数据。")
        return
    total_return = (equity_curve_df['Total_Value'].iloc[-1] / initial_capital) - 1
    total_days = (equity_curve_df.index[-1] - equity_curve_df.index[0]).days
    total_years = total_days / 365.25 if total_days > 0 else 1
    annualized_return = (1 + total_return)**(1 / total_years) - 1 if (1 + total_return) > 0 and total_years > 0 else total_return / total_years if total_years > 0 else 0
    annualized_volatility = returns.std() * np.sqrt(52)
    peak = equity_curve_df['Total_Value'].expanding(min_periods=1).max()
    drawdown = (equity_curve_df['Total_Value'] - peak) / peak
    max_drawdown = abs(drawdown.min())
    sharpe_ratio = (annualized_return - risk_free_rate) / annualized_volatility if annualized_volatility != 0 else 0
    calmar_ratio = annualized_return / max_drawdown if max_drawdown != 0 else 0
    metrics = {"总收益率": total_return, "年化收益率": annualized_return, "年化波动率": annualized_volatility, "最大回撤": max_drawdown, "夏普比率": sharpe_ratio, "卡尔马比率": calmar_ratio}
    for key, value in metrics.items():
        print(f"{key}: {value:.2%}" if "率" in key or "回撤" in key else f"{key}: {value:.2f}")

def get_stock_weekly_data_parallel(symbol_and_dates):
    """
    获取单个股票的周线历史数据（后复权）。
    """
    symbol, start_date, end_date = symbol_and_dates
    try:
        if not (symbol.isdigit() and len(symbol) == 6): return None
        df = ak.stock_zh_a_hist(symbol=symbol, period="weekly", start_date=start_date, end_date=end_date, adjust="hfq")
        date_col, close_col = ('日期', '收盘') if '日期' in df.columns else ('date', 'close')
        if date_col not in df.columns: return None
        df = df[[date_col, close_col]].copy()
        df.columns = ['Date', 'Close']
        df['Date'] = pd.to_datetime(df['Date'])
        return df.set_index('Date')['Close'].rename(symbol)
    except Exception:
        return None

def get_latest_prices(symbols):
    """
    【V34已更新】根据指定的股票列表，逐个获取其最新的实时交易价格。
    """
    print("\n--- 正在获取最新实时价格以生成交易计划... ---")
    prices = {}
    if not symbols: return prices
    for symbol in symbols:
        try:
            stock_quote_df = ak.stock_bid_ask_em(symbol=symbol)
            if stock_quote_df is not None and not stock_quote_df.empty:
                price_series = stock_quote_df.loc[stock_quote_df['item'] == '最新', 'value']
                if not price_series.empty:
                    latest_price = price_series.iloc[0]
                    prices[symbol] = latest_price
                    print(f"  - {symbol}: {latest_price}")
                else:
                    print(f"  - 警告: 在 {symbol} 的行情数据中未找到'最新'价格字段。")
                    prices[symbol] = None
            else:
                print(f"  - 警告: 未能获取到 {symbol} 的任何行情数据。")
                prices[symbol] = None
        except Exception as e:
            print(f"  - 错误: 获取 {symbol} 价格时发生异常: {e}")
            prices[symbol] = None
    return prices

# --- 3. 核心逻辑函数 (重构后) ---

def prepare_data(stock_pool_file, start_date, end_date):
    """
    负责数据准备阶段：读取股票池，并行下载所有股票的周线数据，并处理成统一的DataFrame。
    """
    print("\n--- 步骤1: 并行更新股票周线数据 ---")
    try:
        stock_pool_df = pd.read_csv(stock_pool_file, dtype={'stock_code': str})
        stock_pool_df['stock_code'] = stock_pool_df['stock_code'].str.zfill(6)
    except FileNotFoundError:
        print(f"错误: 股票池文件 '{stock_pool_file}' 未找到!")
        return None, None
    tasks = [(s, start_date, end_date) for s in stock_pool_df['stock_code']]
    all_stocks_series = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        future_to_symbol = {executor.submit(get_stock_weekly_data_parallel, task): task[0] for task in tasks}
        total_tasks = len(tasks)
        for i, future in enumerate(as_completed(future_to_symbol), 1):
            progress = (i / total_tasks) * 100
            print(f"\r下载进度: {progress:.1f}% ({i}/{total_tasks})", end="")
            result = future.result()
            if result is not None and not result.empty:
                all_stocks_series.append(result)
    print("\n数据获取完成。")
    if not all_stocks_series:
        print("错误: 未能获取任何有效的股票数据!")
        return None, None
    price_df = pd.concat(all_stocks_series, axis=1)
    master_date_index = pd.date_range(start=datetime.strptime(start_date, "%Y%m%d"), end=datetime.strptime(end_date, "%Y%m%d"), freq='W-FRI')
    price_df = price_df.reindex(master_date_index).ffill()
    stock_name_map = stock_pool_df.set_index('stock_code')['名称'].to_dict()
    return price_df, stock_name_map

def generate_strategy_signals(current_date, price_df, weekly_returns_df, stock_name_map):
    """
    核心策略函数：根据给定日期的数据，生成目标持仓股票及其权重。
    """
    lookback = PARAMS["LOOKBACK_PERIOD_WEEKS"][1]
    min_return_threshold = PARAMS["MIN_ANNUALIZED_RETURN_THRESHOLD"][1]
    target_count = PARAMS["TARGET_HOLDING_COUNT"][1]
    initial_candidates = []
    for symbol in price_df.columns:
        if symbol not in stock_name_map: continue
        relevant_prices = price_df.loc[:current_date, symbol].dropna()
        if len(relevant_prices) < lookback + 1: continue
        end_price, start_price = relevant_prices.iloc[-1], relevant_prices.iloc[-(lookback + 1)]
        if pd.isna(end_price) or pd.isna(start_price) or start_price == 0: continue
        cumulative_return = (end_price / start_price) - 1
        if (1 + cumulative_return) < 0: continue
        annualized_return = (1 + cumulative_return)**(52 / lookback) - 1
        if annualized_return >= min_return_threshold:
            initial_candidates.append({'code': symbol, 'return': cumulative_return})
    initial_candidates.sort(key=lambda x: x['return'], reverse=True)
    final_target_candidates = initial_candidates[:target_count]
    if not final_target_candidates: return {}
    vol_lookback = PARAMS["VOLATILITY_LOOKBACK_WEEKS"][1]
    final_target_symbols = [item['code'] for item in final_target_candidates]
    relevant_returns = weekly_returns_df.loc[:current_date, final_target_symbols].tail(vol_lookback)
    volatilities = relevant_returns.std()
    volatilities[volatilities == 0] = np.nan
    inv_vols = 1 / volatilities
    if inv_vols.isna().any():
        num_targets = len(final_target_symbols)
        weights = {symbol: 1 / num_targets for symbol in final_target_symbols}
    else:
        weights = (inv_vols / inv_vols.sum()).to_dict()
    return weights

def run_backtest(price_df, stock_name_map):
    """
    【V34.1已修正】执行完整的回测流程，模拟策略从开始到现在的历史表现。
    此版本已恢复完整的持仓快照生成逻辑。
    """
    print("\n--- 步骤2: 执行完整回测以生成最新绩效 ---")
    cash, holdings = PARAMS["INITIAL_CAPITAL"][1], {}
    portfolio_history, transaction_log, position_snapshots = [], [], []
    weekly_returns_df = price_df.pct_change()
    warmup_period = max(PARAMS["LOOKBACK_PERIOD_WEEKS"][1], PARAMS["VOLATILITY_LOOKBACK_WEEKS"][1])

    for current_date in price_df.index:
        if current_date < price_df.index[0] + pd.Timedelta(weeks=warmup_period):
            portfolio_history.append({"Date": current_date, "Cash": cash, "Stocks_Value": 0, "Total_Value": cash})
            continue

        target_weights = generate_strategy_signals(current_date, price_df, weekly_returns_df, stock_name_map)
        final_target_symbols = set(target_weights.keys())
        current_stocks_value = sum(holdings.get(s, 0) * price_df.loc[current_date, s] for s in holdings if pd.notna(price_df.loc[current_date, s]))
        total_portfolio_value = cash + current_stocks_value
        trades_to_execute = []
        
        # ... （交易指令生成逻辑与之前版本相同） ...
        symbols_to_sell = set(holdings.keys()) - final_target_symbols
        for symbol in symbols_to_sell: trades_to_execute.append({'action': 'SELL', 'symbol': symbol, 'shares': holdings[symbol]})
        for symbol, weight in target_weights.items():
            current_shares = holdings.get(symbol, 0)
            current_price = price_df.loc[current_date, symbol]
            if pd.isna(current_price): continue
            target_value = total_portfolio_value * weight
            target_shares = (target_value / current_price) // PARAMS["LOT_SIZE"][1] * PARAMS["LOT_SIZE"][1]
            shares_to_trade = target_shares - current_shares
            if shares_to_trade > 0: trades_to_execute.append({'action': 'BUY', 'symbol': symbol, 'shares': shares_to_trade})
            elif shares_to_trade < 0: trades_to_execute.append({'action': 'SELL', 'symbol': symbol, 'shares': abs(shares_to_trade)})
        
        # ... （交易执行逻辑与之前版本相同） ...
        for trade in [t for t in trades_to_execute if t['action'] == 'SELL']:
            symbol, shares = trade['symbol'], trade['shares']
            sell_price = price_df.loc[current_date, symbol]
            if pd.isna(sell_price) or shares <= 0: continue
            value = shares * sell_price
            commission, stamp_duty = max(PARAMS["MIN_COMMISSION"][1], value * PARAMS["COMMISSION_RATE"][1]), value * PARAMS["STAMP_DUTY_RATE"][1]
            cash += value - commission - stamp_duty
            holdings[symbol] = holdings.get(symbol, 0) - shares
            if holdings[symbol] <= 0: del holdings[symbol]
            transaction_log.append({"Date": current_date.strftime('%Y-%m-%d'), "Stock": symbol, "Name": stock_name_map.get(symbol, 'N/A'), "Type": "SELL", "Shares": shares, "Price": sell_price, "Value": value, "Commission": commission, "Stamp_Duty": stamp_duty})
        for trade in [t for t in trades_to_execute if t['action'] == 'BUY']:
            symbol, shares = trade['symbol'], trade['shares']
            buy_price = price_df.loc[current_date, symbol]
            if pd.isna(buy_price) or shares <= 0: continue
            cost, commission = shares * buy_price, max(PARAMS["MIN_COMMISSION"][1], shares * buy_price * PARAMS["COMMISSION_RATE"][1])
            if cash >= cost + commission:
                cash -= (cost + commission)
                holdings[symbol] = holdings.get(symbol, 0) + shares
                transaction_log.append({"Date": current_date.strftime('%Y-%m-%d'), "Stock": symbol, "Name": stock_name_map.get(symbol, 'NA'), "Type": "BUY", "Shares": shares, "Price": buy_price, "Value": cost, "Commission": commission, "Stamp_Duty": 0})

        final_stocks_value = sum(holdings[s] * price_df.loc[current_date, s] for s in holdings if pd.notna(price_df.loc[current_date, s]))
        final_total_value = cash + final_stocks_value
        portfolio_history.append({"Date": current_date, "Cash": cash, "Stocks_Value": final_stocks_value, "Total_Value": final_total_value})
        
        # --- 【已恢复】生成详细的持仓快照 ---
        snapshot = {'Date': current_date.strftime('%Y-%m-%d'), 'Total_Value': final_total_value, 'Cash': cash}
        max_holding_count_for_snapshot = PARAMS["TARGET_HOLDING_COUNT"][1]
        
        # 按当前市值对持仓进行排序
        sorted_holdings = sorted(holdings.items(), 
                                 key=lambda item: item[1] * price_df.loc[current_date, item[0]] if pd.notna(price_df.loc[current_date, item[0]]) else 0, 
                                 reverse=True)
        
        # 填充快照的前N个持仓信息
        for i in range(max_holding_count_for_snapshot):
            if i < len(sorted_holdings):
                symbol, shares = sorted_holdings[i]
                price = price_df.loc[current_date, symbol]
                value = shares * price if pd.notna(price) else 0
                snapshot[f'Stock_{i+1}_Name'] = stock_name_map.get(symbol, 'N/A')
                snapshot[f'Stock_{i+1}_Code'] = symbol
                snapshot[f'Stock_{i+1}_Price'] = price
                snapshot[f'Stock_{i+1}_Shares'] = shares
                snapshot[f'Stock_{i+1}_Value'] = value
            else:
                # 如果持仓数不足N，则用空值填充剩余列
                for col_suffix in ['Name', 'Code', 'Price', 'Shares', 'Value']:
                    snapshot[f'Stock_{i+1}_{col_suffix}'] = None
        position_snapshots.append(snapshot)

    portfolio_df = pd.DataFrame(portfolio_history).set_index('Date')
    transaction_df = pd.DataFrame(transaction_log)
    position_df = pd.DataFrame(position_snapshots)
    
    return portfolio_df, transaction_df, position_df

def generate_trade_plan(target_weights, stock_name_map):
    """
    生成本周的最终交易计划。
    """
    print("\n\n" + "="*25 + " 本周交易计划生成器 " + "="*25)
    if not target_weights:
        print("  - 最终目标: 空仓。")
        return
    total_capital_input = ""
    while not total_capital_input.isdigit() or int(total_capital_input) <= 0:
        total_capital_input = input("\n>>> 请输入您当前用于本策略的总市值（正整数，如 1234567）: ")
    total_capital = int(total_capital_input)
    target_symbols = list(target_weights.keys())
    latest_prices = get_latest_prices(target_symbols)
    trade_plan = []
    actual_total_stock_value = 0
    for symbol, target_weight in target_weights.items():
        name = stock_name_map.get(symbol, "N/A")
        latest_price = latest_prices.get(symbol)
        if latest_price is None or latest_price <= 0:
            trade_plan.append({"代码": symbol, "名称": name, "目标权重": target_weight, "最新价": "N/A", "应持股数": 0, "计划市值": 0})
            continue
        target_value = total_capital * target_weight
        shares_to_hold = (target_value / latest_price) // PARAMS["LOT_SIZE"][1] * PARAMS["LOT_SIZE"][1]
        actual_value = shares_to_hold * latest_price
        actual_total_stock_value += actual_value
        trade_plan.append({"代码": symbol, "名称": name, "目标权重": target_weight, "最新价": latest_price, "应持股数": int(shares_to_hold), "计划市值": actual_value})
    print("\n【本周最终交易计划】")
    trade_plan_df = pd.DataFrame(trade_plan)
    print(trade_plan_df.to_string(index=False, columns=["代码", "名称", "目标权重", "最新价", "应持股数", "计划市值"], formatters={'目标权重': '{:.2%}'.format, '最新价': '{:.2f}'.format, '计划市值': '{:,.2f}'.format}))
    remaining_cash = total_capital - actual_total_stock_value
    print("-" * 80)
    print(f"计划持股总市值: {actual_total_stock_value:,.2f} ({actual_total_stock_value/total_capital:.2%})")
    print(f"预计剩余现金: {remaining_cash:,.2f} ({remaining_cash/total_capital:.2%})")
    print(f"合计: {total_capital:,.2f}")
    print("-" * 80)

# --- 4. 主执行逻辑 (重构后的指挥中心) ---
def run_main_process(output_dir):
    """
    主流程控制函数，负责按顺序调用各个模块，完成整个决策流程。
    """
    print(f"--- 启动实盘决策辅助程序 ({CODE_VERSION}) ---")
    print(f"所有输出文件将保存在: {output_dir}")
    script_path = os.path.abspath(__file__)
    stock_pool_file = os.path.join(os.path.dirname(script_path), "alpha_pool_final_2025-09.csv")
    parameters_file, transaction_log_file, position_snapshot_file = [os.path.join(output_dir, f) for f in ["parameters.txt", "transactions.csv", "positions.csv"]]
    with open(parameters_file, 'w', encoding='utf-8') as f:
        f.write(f"策略参数 - {CODE_VERSION}\n决策时间: {datetime.now().strftime('%Y%m%d_%H%M%S')}\n" + "="*40 + "\n")
        for key, (desc, value) in PARAMS.items(): f.write(f"{key} ({desc}): {value}\n")
    print(f"策略参数已保存至: {parameters_file}")
    start_date, end_date = PARAMS["START_DATE_FOR_DATA"][1], date.today().strftime("%Y%m%d")
    price_df, stock_name_map = prepare_data(stock_pool_file, start_date, end_date)
    if price_df is None: return
    updated_data_file = os.path.join(output_dir, f"stock_weekly_data_updated_on_{end_date}.csv")
    price_df.to_csv(updated_data_file)
    print(f"周线数据更新完成，已保存至: {updated_data_file}")
    portfolio_df, transaction_df, position_df = run_backtest(price_df, stock_name_map)
    print("\n\n" + "="*30 + " 绩效分析 " + "="*30)
    if not portfolio_df.empty:
        calculate_performance_metrics(portfolio_df, PARAMS["INITIAL_CAPITAL"][1], PARAMS["RISK_FREE_RATE"][1])
        one_year_ago = portfolio_df.index[-1] - timedelta(weeks=52)
        recent_portfolio_df = portfolio_df[portfolio_df.index >= one_year_ago]
        if not recent_portfolio_df.empty and len(recent_portfolio_df) > 1:
            initial_capital_recent_row = portfolio_df.loc[portfolio_df.index < one_year_ago]
            if not initial_capital_recent_row.empty:
                calculate_performance_metrics(recent_portfolio_df, initial_capital_recent_row.iloc[-1]['Total_Value'], PARAMS["RISK_FREE_RATE"][1], period_name="最近一年")
    if not transaction_df.empty: transaction_df.to_csv(transaction_log_file, index=False, encoding='utf-8-sig')
    if not position_df.empty: position_df.to_csv(position_snapshot_file, index=False, encoding='utf-8-sig')
    print("\n\n" + "="*25 + " 最新调仓决策信号 " + "="*25)
    current_date = price_df.index[-1]
    print(f"决策基准日 (最近一个周五): {current_date.strftime('%Y-%m-%d')}")
    latest_target_weights = generate_strategy_signals(current_date, price_df, price_df.pct_change(), stock_name_map)
    print("\n【最终目标持仓及权重】")
    if not latest_target_weights: print("  - 空仓")
    else:
        print(f"  {'Code':<10}{'Name':<12}{'Target_Weight':<15}\n  {'-'*10}{'-'*12}{'-'*15}")
        for code, weight in latest_target_weights.items(): print(f"  {code:<10}{stock_name_map.get(code, 'N/A'):<12}{weight:.2%}")
    generate_trade_plan(latest_target_weights, stock_name_map)
    print("\n--- 程序执行完毕 ---")

# --- 5. 程序主入口 ---
if __name__ == "__main__":
    try:
        script_path = os.path.abspath(__file__)
    except NameError:
        script_path = os.path.abspath("realtime_decision_v34.py")
    script_dir = os.path.dirname(script_path)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    output_dir = os.path.join(script_dir, f"decision_{CODE_VERSION}_{timestamp}")
    os.makedirs(output_dir, exist_ok=True)
    try:
        shutil.copy2(script_path, os.path.join(output_dir, os.path.basename(script_path)))
        print(f"当前脚本已备份至: {output_dir}")
    except Exception as e:
        print(f"警告: 备份脚本文件失败: {e}")
    log_file_path = os.path.join(output_dir, "run_log.txt")
    original_stdout = sys.stdout
    log_file = open(log_file_path, 'w', encoding='utf-8')
    sys.stdout = Tee(original_stdout, log_file)
    try:
        run_main_process(output_dir)
    finally:
        sys.stdout = original_stdout
        log_file.close()