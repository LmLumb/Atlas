import os
import sys
import pandas as pd
import numpy as np

# Adjust sys.path to find local project modules
sys.path.append(r"c:\Users\AndreaPoli\pyproject\BT")
os.chdir(r"c:\Users\AndreaPoli\pyproject\BT")

from analysis import _get_connection, load_backtest_results
from charts.risk_analytics import calculate_risk_metrics

conn = _get_connection()
# Get the latest saved backtest
latest_bt = conn.execute("SELECT id, name FROM saved_backtests ORDER BY id DESC LIMIT 1").fetchone()
if not latest_bt:
    print("No saved backtests found.")
    conn.close()
    exit(1)

bt_id, bt_name = latest_bt
print(f"Latest Backtest ID: {bt_id}, Name: {bt_name}")
conn.close()

# Load the full results and metadata
loaded = load_backtest_results(bt_id)
results = loaded['results']
meta = loaded['metadata']

# Build price_df
def clean_ticker(t):
    if not t: return ""
    t = str(t).strip().upper()
    for suffix in [" EQUITY", " INDEX", " CURNCY"]:
        if t.endswith(suffix):
            return t[:-len(suffix)].strip()
    return t

df = pd.DataFrame(results)
df['Date'] = pd.to_datetime(df['Date'])
price_df = df.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
price_df = price_df.rename(columns=lambda x: clean_ticker(x))

all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='D')
price_df = price_df.reindex(all_days).ffill()

base_ccy = meta.get('base_ccy', 'USD')
valid_assets = meta.get('valid_assets', [])
for a in valid_assets:
    a['ticker'] = clean_ticker(a['ticker'])

from analysis import get_fx_mappings
fx_map = get_fx_mappings()

for asset in valid_assets:
    if asset['currency'] != base_ccy:
        fx = clean_ticker(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
        if asset['ticker'] in price_df.columns and fx in price_df.columns:
            price_df[asset['ticker']] = price_df[asset['ticker']] * price_df[fx]

asset_tickers = [a['ticker'] for a in valid_assets]
weights_map = {a['ticker']: float(a['weight']) for a in valid_assets}
total_weight = sum(weights_map.values()) or 1
up_bench = clean_ticker(meta.get('bench_ticker'))

print(f"Asset Tickers: {asset_tickers}")
print(f"Weights Map: {weights_map}")

# ──────────────────────────────────────────────────────────
# SIMULATE: Table Calculation (update_risk_metrics) for 3M
# ──────────────────────────────────────────────────────────
rebased_df = pd.DataFrame(index=price_df.index)
for ticker in price_df.columns:
    series = price_df[ticker]
    first_valid = series.first_valid_index()
    if first_valid is not None:
        base_price = series.loc[first_valid]
        rebased_df[ticker] = (series / base_price) * 100 if base_price != 0 else 0
    else:
        rebased_df[ticker] = np.nan

portfolio_val = pd.Series(0.0, index=price_df.index, dtype=float)
for ticker, weight in weights_map.items():
    if ticker in rebased_df.columns:
        portfolio_val += rebased_df[ticker].fillna(0) * (weight / total_weight)

asset_returns_full = price_df[asset_tickers].pct_change().dropna()
w_series = pd.Series({t: weights_map[t]/total_weight for t in asset_tickers})
daily_p_ret = (asset_returns_full * w_series).sum(axis=1)

bench_val = rebased_df[up_bench] if up_bench and up_bench in rebased_df.columns else None
daily_b_ret = bench_val.pct_change() if bench_val is not None else None

# Slice for 3M
max_date = daily_p_ret.index.max()
start_date = max_date - pd.DateOffset(months=3)
daily_p_ret_sliced = daily_p_ret[daily_p_ret.index >= start_date].dropna()

price_sub = price_df[price_df.index >= start_date]
price_df_sliced = price_df.copy()
if not price_sub.empty:
    loc = price_df.index.get_loc(price_sub.index.min())
    if loc > 0:
        price_df_sliced = price_df.iloc[loc - 1:]
    else:
        price_df_sliced = price_sub
else:
    price_df_sliced = price_sub

# Calculate using engine
pp95, metrics_store, hp95, hp99 = calculate_risk_metrics(
    daily_p_ret_sliced, 
    daily_b_ret, 
    asset_tickers, 
    weights_map, 
    price_df_sliced, 
    total_weight, 
    up_bench
)
table_betas = {item['ticker']: item['beta'] for item in metrics_store['daily_contrib_data']}
print(f"\n--- TABLE BETA (3M) ---")
print(f"MU US Beta from table: {table_betas.get('MU US')}")

# ──────────────────────────────────────────────────────────
# SIMULATE: Pop-up Calculation (update_beta_modal_content) for 3M
# ──────────────────────────────────────────────────────────
asset_returns_modal = price_df[asset_tickers].pct_change().dropna()
w_series_modal = pd.Series({t: weights_map[t]/total_weight for t in asset_tickers})
daily_p_ret_modal = (asset_returns_modal * w_series_modal).sum(axis=1)
asset_pct_modal = asset_returns_modal['MU US']

aligned = pd.concat([asset_pct_modal, daily_p_ret_modal], axis=1)
aligned.columns = ['Asset', 'Portfolio']

max_date_modal = aligned.index.max()
start_date_modal = max_date_modal - pd.DateOffset(months=3)
aligned_sliced = aligned[aligned.index >= start_date_modal].dropna()

cov_daily = aligned_sliced['Asset'].cov(aligned_sliced['Portfolio'])
var_daily_p = aligned_sliced['Portfolio'].var()
modal_beta = cov_daily / var_daily_p if var_daily_p > 0 else 0

print(f"\n--- MODAL BETA (3M) ---")
print(f"MU US Beta from modal: {modal_beta}")
print(f"Date match? table len={len(daily_p_ret_sliced)}, modal len={len(aligned_sliced)}")
print(f"Table start={daily_p_ret_sliced.index.min()}, end={daily_p_ret_sliced.index.max()}")
print(f"Modal start={aligned_sliced.index.min()}, end={aligned_sliced.index.max()}")
