"""
charts/heatmap_returns.py
-------------------------
Builds the monthly returns heatmap (Year × Month grid) for both the
portfolio and the optional benchmark, using a shared colour scale so
the two grids are directly comparable.

Colour scale: RdYlGn  (red = bad, green = good)
"""

import pandas as pd
import numpy as np
import plotly.express as px


MONTH_NAMES = {
    1: 'Jan', 2: 'Feb', 3: 'Mar', 4: 'Apr',
    5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Aug',
    9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dec'
}
COLORSCALE = 'RdYlGn'


def _monthly_returns(daily_series: pd.Series) -> pd.Series:
    """
    Resample a daily price/value series to month-end % changes.
    Robust version: if M-1 is missing, uses the first price of current month.
    """
    if daily_series is None or daily_series.empty:
        return pd.Series(dtype=float)

    m_ends = daily_series.resample('ME').last()
    ticker_rets = []

    for i in range(len(m_ends)):
        end_date  = m_ends.index[i]
        end_val   = m_ends.iloc[i]
        
        # 1. Try previous month end
        start_val = m_ends.iloc[i-1] if i > 0 else None
        
        if start_val and start_val != 0 and not pd.isna(start_val):
            ticker_rets.append((end_val / start_val - 1) * 100)
        else:
            ticker_rets.append(np.nan)

    return pd.Series(ticker_rets, index=m_ends.index)


def _series_to_pivot(monthly_series: pd.Series) -> pd.DataFrame:
    """Convert a monthly series into a (Year × MonthName) pivot table."""
    df = monthly_series.reset_index()
    df.columns = ['Date', 'Value']
    df['Year']  = df['Date'].dt.year
    df['Month'] = df['Date'].dt.month
    pivot = df.pivot(index='Year', columns='Month', values='Value')
    pivot.columns = [MONTH_NAMES[m] for m in pivot.columns if m in MONTH_NAMES]
    return pivot


def _shared_z_range(s1: pd.Series, s2: pd.Series | None):
    """Return (zmin, zmax) spanning both series for a shared colour axis."""
    if s2 is None or s2.empty:
        return s1.min(), s1.max()
    return min(s1.min(), s2.min()), max(s1.max(), s2.max())


def _build_single_heatmap(pivot: pd.DataFrame, title: str,
                           zmin: float, zmax: float):
    fig = px.imshow(
        pivot,
        text_auto=".2f",
        color_continuous_scale=COLORSCALE,
        title=title,
        aspect="auto",
        zmin=zmin,
        zmax=zmax,
    )
    fig.update_layout(
        font_family="Inter",
        title_font_size=16,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(t=50, b=10, l=10, r=10),
    )
    return fig


def build_returns_heatmaps(portfolio_val: pd.Series,
                            bench_val: pd.Series | None,
                            bench_name: str | None):
    """
    Build monthly-returns heatmaps for portfolio (and optionally benchmark).

    Parameters
    ----------
    portfolio_val : Series – portfolio value rebased to 100 (daily)
    bench_val     : Series or None – benchmark value rebased to 100 (daily)
    bench_name    : str or None – label used in the benchmark chart title

    Returns
    -------
    (fig_portfolio, fig_benchmark_or_None)
    """
    monthly_p = _monthly_returns(portfolio_val).dropna()
    monthly_b = _monthly_returns(bench_val).dropna() if bench_val is not None else None

    zmin, zmax = _shared_z_range(monthly_p, monthly_b)

    fig_p = _build_single_heatmap(
        _series_to_pivot(monthly_p),
        "Portfolio – Monthly Returns (%)",
        zmin, zmax,
    )

    fig_b = None
    if monthly_b is not None:
        fig_b = _build_single_heatmap(
            _series_to_pivot(monthly_b),
            f"Benchmark ({bench_name}) – Monthly Returns (%)",
            zmin, zmax,
        )

    return fig_p, fig_b
