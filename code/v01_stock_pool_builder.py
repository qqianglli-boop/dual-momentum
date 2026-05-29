import pandas as pd
import akshare as ak
from tqdm import tqdm
import time
import os
import requests
import urllib3

# --- Part 0.5: 网络请求重试装饰器 ---
def retry_on_network_error(retries=3, delay=5):
    """一个装饰器，用于在发生网络错误时自动重试函数"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            for i in range(retries):
                try:
                    return func(*args, **kwargs)
                except (requests.exceptions.RequestException, urllib3.exceptions.ProtocolError) as e:
                    print(f"\n网络错误发生在 {func.__name__}: {e}")
                    if i < retries - 1:
                        print(f"将在 {delay} 秒后重试 (尝试 {i+2}/{retries})...")
                        time.sleep(delay)
                    else:
                        print(f"所有 {retries} 次重试均失败。放弃函数 {func.__name__}。")
                        return None
        return wrapper
    return decorator

# --- Part 1: 数据获取函数 (包装后) ---
@retry_on_network_error()
def get_a_shares(): return ak.stock_info_a_code_name()

@retry_on_network_error()
def get_hk_shares(): return ak.stock_hk_spot_em()

@retry_on_network_error()
def get_etf_list(): return ak.fund_etf_spot_em()

# --- Part 2: 核心业务逻辑函数 ---
def get_etf_holdings_and_save(etf_df, etf_holdings_dir):
    """获取所有场内ETF的持仓信息，并单独保存每个ETF的持仓"""
    exclude_keywords = ['债', '黄金', '货币', '油', '商品', '期货', '国债', '债券']
    pattern = '|'.join(exclude_keywords)
    
    if '名称' in etf_df.columns:
        etf_df_filtered = etf_df[~etf_df['名称'].str.contains(pattern, na=False)].copy()
        etf_symbols = etf_df_filtered[['代码', '名称']].to_dict('records')
    else: return pd.DataFrame()
    
    print(f"找到 {len(etf_symbols)} 只潜在的股票型ETF，开始遍历获取持仓...")
    all_holdings = []
    
    for etf in tqdm(etf_symbols, desc="获取ETF持仓"):
        try:
            etf_holding_df = ak.fund_portfolio_hold_em(symbol=etf['代码'], date="2025")
            if etf_holding_df is not None and '占净值比例' in etf_holding_df.columns:
                stock_holdings = etf_holding_df[etf_holding_df['占净值比例'].notna()]
                if not stock_holdings.empty:
                    safe_etf_name = etf['名称'].replace('*','_').replace('/','_').replace(':', '_')
                    filename = os.path.join(etf_holdings_dir, f"{etf['代码']}_{safe_etf_name}.csv")
                    stock_holdings.to_csv(filename, index=False, encoding='utf-8-sig')
                    for _, row in stock_holdings.iterrows():
                        all_holdings.append({'etf_code': etf['代码'], 'stock_code': row['股票代码'], 'stock_name': row['股票名称']})
        except Exception: continue
        time.sleep(0.05)
        
    print(f"\n成功处理了 {len(all_holdings)} 条持仓记录。")
    return pd.DataFrame(all_holdings)

# --- 这是我们最终验证通过的行业映射模块 ---
def get_industry_mapping():
    """获取A股的行业分类映射，使用东方财富数据源"""
    print("正在获取A股行业分类映射 (基于东方财富)...")
    
    # 步骤 1: 获取所有行业板块列表
    industry_boards_df = ak.stock_board_industry_name_em()
    if industry_boards_df is None or industry_boards_df.empty:
        print("获取行业板块列表失败，无法进行行业映射。")
        return pd.DataFrame(), None # 同时返回一个None表示板块列表本身失败

    # 步骤 2: 遍历板块列表，获取其成分股
    industry_map = {}
    board_names = industry_boards_df['板块名称'].tolist()
    for board_name in tqdm(board_names, desc="映射行业成分股"):
        try:
            cons_df = ak.stock_board_industry_cons_em(symbol=board_name)
            if cons_df is not None and not cons_df.empty:
                for code in cons_df['代码']:
                    industry_map[code] = board_name
            time.sleep(0.1) # 增加一点延时，更稳健
        except Exception:
            continue
            
    if not industry_map: 
        print("未能构建任何行业映射关系。")
        return pd.DataFrame(), industry_boards_df
    
    industry_map_df = pd.DataFrame(list(industry_map.items()), columns=['stock_code', 'industry'])
    print("行业分类映射构建完成。")
    return industry_map_df, industry_boards_df # 返回映射关系和板块列表


# --- Part 3: 主程序入口 (Main Execution) ---
def run_stock_pool_pipeline(min_etf_count=10, top_n_per_industry=2):
    """完整的处理流程"""
    timestamp_str = time.strftime("%Y%m%d_%H%M%S")
    main_output_dir = f"output_{timestamp_str}"
    etf_holdings_subdir = os.path.join(main_output_dir, "etf_holdings")
    os.makedirs(etf_holdings_subdir, exist_ok=True)
    print(f"所有输出文件将保存在: {main_output_dir}")

    # 步骤 1: 获取并保存A股和港股列表
    print("\n--- 步骤 1: 获取所有股票列表 ---")
    a_shares_df = get_a_shares()
    hk_shares_df = get_hk_shares()
    if a_shares_df is None or hk_shares_df is None: return
    a_shares_df.to_csv(os.path.join(main_output_dir, "a_shares_list.csv"), index=False, encoding='utf-8-sig')
    hk_shares_df.to_csv(os.path.join(main_output_dir, "hk_shares_list.csv"), index=False, encoding='utf-8-sig')
    print(f"成功获取并保存 {len(a_shares_df)} 只A股和 {len(hk_shares_df)} 只港股的列表。")

    # 步骤 2: 获取并保存ETF列表
    print("\n--- 步骤 2: 获取所有ETF列表 ---")
    etf_list_df = get_etf_list()
    if etf_list_df is None: return
    etf_list_df.to_csv(os.path.join(main_output_dir, "etf_list.csv"), index=False, encoding='utf-8-sig')
    print(f"成功获取并保存 {len(etf_list_df)} 只ETF的列表。")

    # 步骤 3: 获取ETF持仓
    print("\n--- 步骤 3: 获取ETF持仓详情 ---")
    holdings_df = get_etf_holdings_and_save(etf_list_df, etf_holdings_subdir)
    if holdings_df.empty: return
        
    # 步骤 4: 统计与排序
    print("\n--- 步骤 4: 统计与排序 ---")
    etf_count_df = holdings_df.groupby('stock_code').size().reset_index(name='etf_count')
    a_shares_df.rename(columns={'code': 'stock_code', 'name': '名称'}, inplace=True, errors='ignore')
    hk_shares_df.rename(columns={'代码': 'stock_code', '名称': '名称'}, inplace=True, errors='ignore')
    all_stocks_info_df = pd.concat([a_shares_df[['stock_code', '名称']], hk_shares_df[['stock_code', '名称']]], ignore_index=True)
    merged_count_df = pd.merge(etf_count_df, all_stocks_info_df, on='stock_code', how='left')
    all_stocks_by_etf_count = merged_count_df.sort_values(by='etf_count', ascending=False).reset_index(drop=True)
    all_stocks_by_etf_count.to_csv(os.path.join(main_output_dir, "all_stocks_by_etf_count.csv"), index=False, encoding='utf-8-sig')
    print("已保存按ETF持有数排序的所有股票列表。")

    # 步骤 5: 构建行业龙头股票池
    print("\n--- 步骤 5: 构建行业龙头股票池 ---")
    industry_map_df, industry_boards_df = get_industry_mapping()

    # 新增动作: 保存行业板块列表
    if industry_boards_df is not None:
        industry_boards_df.to_csv(os.path.join(main_output_dir, "industry_boards_list.csv"), index=False, encoding='utf-8-sig')
        print("已成功保存行业板块列表。")
    
    if industry_map_df.empty:
        print("因行业映射关系构建失败，无法生成最终的行业龙头股票池。")
        return
    
    final_merged_df = pd.merge(all_stocks_by_etf_count, industry_map_df, on='stock_code', how='left')
    candidate_pool = final_merged_df[final_merged_df['etf_count'] >= min_etf_count].copy()
    candidate_pool.dropna(subset=['名称', 'industry'], inplace=True)
    
    if candidate_pool.empty:
        print(f"初步筛选后没有股票满足条件（被至少 {min_etf_count} 只ETF持有且行业明确），请尝试放宽参数。")
        return

    final_pool = candidate_pool.groupby('industry').head(top_n_per_industry).reset_index(drop=True)
    final_pool_sorted = final_pool.sort_values(by=['industry', 'etf_count'], ascending=[True, False])
    final_pool_sorted.to_csv(os.path.join(main_output_dir, "industry_leader_stock_pool.csv"), index=False, encoding='utf-8-sig')
    
    print("\n" + "="*60 + "\n             最终构建的行业龙头股票池\n" + "="*60)
    pd.set_option('display.max_rows', 200)
    pd.set_option('display.width', 120)
    print(final_pool_sorted[['stock_code', '名称', 'industry', 'etf_count']])
    print("="*60 + f"\n最终股票池构建完成，共计 {len(final_pool_sorted)} 只股票。")
    print(f"结果已保存到: {os.path.join(main_output_dir, 'industry_leader_stock_pool.csv')}")


if __name__ == '__main__':
    MIN_ETF_HOLDINGS = 10
    TOP_N_IN_INDUSTRY = 2
    print("开始执行股票池构建与数据保存任务...")
    run_stock_pool_pipeline(min_etf_count=MIN_ETF_HOLDINGS, top_n_per_industry=TOP_N_IN_INDUSTRY)
    print("\n所有任务执行完毕。")