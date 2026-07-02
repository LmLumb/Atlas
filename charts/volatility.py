"""
charts/volatility.py
--------------------
Builds the 1-month (21-day) rolling annualised volatility comparison chart
between the portfolio and the benchmark.
Also returns the average portfolio volatility and the Sharpe ratio used
in the summary cards.
"""

import pandas as pd
import plotly.express as px


TRADING_DAYS_PER_YEAR = 252
ROLLING_WINDOW_1M     = 21    # approx 1 calendar month in trading days


def build_volatility_chart(portfolio_daily_returns: pd.Series,
                            bench_daily_returns: pd.Series | None):
    """
    Build the 1M rolling annualised volatility chart.

    Parameters
    ----------
    portfolio_daily_returns : Series of daily % returns for the portfolio
    bench_daily_returns     : Series or None

    Returns
    -------
    (fig, avg_vol_float, sharpe_float)
        avg_vol  – mean annualised volatility of the portfolio over the period
        sharpe   – annualised Sharpe ratio (no risk-free rate)
    """
    vol_portfolio = (
        portfolio_daily_returns
        .rolling(window=ROLLING_WINDOW_1M)
        .std() * (TRADING_DAYS_PER_YEAR ** 0.5) * 100
    )

    plot_rows = vol_portfolio.reset_index()
    plot_rows.columns = ['Date', 'Vol']
    plot_rows['Source'] = 'PORTFOLIO'

    if bench_daily_returns is not None:
        vol_bench = (
            bench_daily_returns
            .rolling(window=ROLLING_WINDOW_1M)
            .std() * (TRADING_DAYS_PER_YEAR ** 0.5) * 100
        )
        tmp = vol_bench.reset_index()
        tmp.columns = ['Date', 'Vol']
        tmp['Source'] = 'BENCHMARK'
        plot_rows = pd.concat([plot_rows, tmp])

    fig = px.line(
        plot_rows, x='Date', y='Vol', color='Source',
        title="1M Rolling Volatility Comparison (%)",
        color_discrete_map={'PORTFOLIO': '#000000', 'BENCHMARK': '#ff4d4d'},
    )

    # Summary scalars
    avg_vol = vol_portfolio.mean()
    std_ret  = portfolio_daily_returns.std()
    sharpe   = (
        (portfolio_daily_returns.mean() / std_ret) * (TRADING_DAYS_PER_YEAR ** 0.5)
        if std_ret > 0 else 0
    )

    return fig, avg_vol, sharpe
