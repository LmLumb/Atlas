import sqlite3
import pandas as pd
import numpy as np

conn = sqlite3.connect('cache/market_data.db')

# Helper to clean tickers
def clean_ticker(t):
    if not t: return ""
    t = str(t).strip().upper()
    for suffix in [" EQUITY", " INDEX", " CURNCY", " UW EQUITY", " UQ EQUITY", " UN EQUITY", " GY EQUITY"]:
        if t.endswith(suffix):
            t = t[:-len(suffix)].strip()
    return t

# 1. Load active factors for set 4
factors = conn.execute("SELECT name, ticker_num, ticker_den FROM factor_components WHERE factor_set_id=4").fetchall()
print("Factors:", factors)

# 2. Get portfolio weights for basket 8
weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = 8", conn)
weights_df['ticker'] = weights_df['ticker'].apply(clean_ticker)
weights_df['date'] = pd.to_datetime(weights_df['date'])

# 3. Load historical prices and clean tickers in pandas
prices_df = pd.read_sql("SELECT ticker, date, price FROM historical_prices", conn)
prices_df['cleaned_ticker'] = prices_df['ticker'].apply(clean_ticker)
prices_df['date'] = pd.to_datetime(prices_df['date'])

# Pivot prices
price_df = prices_df.drop_duplicates(subset=['date', 'cleaned_ticker']).pivot(index='date', columns='cleaned_ticker', values='price')

# Fill missing
all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='B')
price_df = price_df.reindex(all_days).ffill()

# 4. Construct portfolio returns (dynamic weights for basket 8)
weights_pivot = weights_df.pivot(index='date', columns='ticker', values='weight')
weights_pivot = weights_pivot.reindex(price_df.index).ffill()

# Reconstruct portfolio returns
asset_returns = price_df[[c for c in weights_pivot.columns if c in price_df.columns]].pct_change()
weights_shifted = weights_pivot[[c for c in weights_pivot.columns if c in price_df.columns]].shift(1)
p_returns = (asset_returns * weights_shifted).sum(axis=1)

# filter valid mask
valid_mask = weights_shifted.dropna(how='all').index
p_returns = p_returns[p_returns.index.isin(valid_mask)]

portfolio_val = (1 + p_returns.fillna(0)).cumprod() * 100
portfolio_val = portfolio_val.reindex(price_df.index).ffill()

daily_p_ret = portfolio_val.pct_change().dropna()

# 5. Reconstruct factors
factor_returns_df = pd.DataFrame(index=daily_p_ret.index)
for name, num, den in factors:
    c_num, c_den = clean_ticker(num), clean_ticker(den)
    if c_num in price_df.columns:
        if c_den == '1' or not c_den:
            factor_returns_df[name] = price_df[c_num].pct_change().dropna() * 100
        elif c_den in price_df.columns:
            factor_returns_df[name] = (price_df[c_num] / price_df[c_den]).pct_change().dropna() * 100

# Apply 3M Filter
last_date = daily_p_ret.index.max()
start_offset = last_date - pd.DateOffset(months=3)

p_ret_filtered = daily_p_ret[daily_p_ret.index >= start_offset] * 100
factor_returns_filtered = factor_returns_df[factor_returns_df.index >= start_offset]

print(f"Data points in 3M window: {len(p_ret_filtered)}")

# 6. Multivariate Regression
import statsmodels.api as sm
X_multi = sm.add_constant(factor_returns_filtered)
model_multi = sm.OLS(p_ret_filtered, X_multi).fit()
print("\n=== MULTIVARIATE REGRESSION ===\n")
print(model_multi.summary())

# 7. Univariate Regression for each factor
print("\n=== UNIVARIATE REGRESSIONS ===\n")
for col in factor_returns_filtered.columns:
    X_uni = sm.add_constant(factor_returns_filtered[col])
    model_uni = sm.OLS(p_ret_filtered, X_uni).fit()
    print(f"Factor: {col}")
    print(f"  Univariate Beta: {model_uni.params[col]:.4f}")
    print(f"  Univariate R-squared: {model_uni.rsquared:.4f}")

conn.close()
