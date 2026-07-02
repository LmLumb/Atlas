"""
charts/heatmap_sharpe.py
------------------------
Builds the monthly Sharpe ratio heatmap (Year × Month grid) for portfolio
and optional benchmark, with a shared colour scale.

Monthly Sharpe = (mean daily return / std daily return) × √252
applied on each month's daily return observations independently.

Colour scale: YlOrRd  (yellow = low, red = high)
"""

import pandas as pd
import plotly.express as px


MONTH_NAMES = {
    1: 'Jan', 2: 'Feb', 3: 'Mar', 4: 'Apr',
    5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Aug',
    9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dec'
}
COLORSCALE   = 'YlOrRd'
TRADING_DAYS = 252


def _monthly_sharpe(daily_returns: pd.Series) -> pd.Series:
    """
    Compute a monthly Sharpe series by applying the Sharpe formula to each
    month's individual daily return observations.
    """
    def _sharpe(x):
        if len(x) > 1 and x.std() > 0:
            return (x.mean() / x.std()) * (TRADING_DAYS ** 0.5)
        return 0

    return daily_returns.resample('ME').apply(_sharpe).dropna()


def _series_to_pivot(monthly_series: pd.Series) -> pd.DataFrame:
    df = monthly_series.reset_index()
    df.columns = ['Date', 'Value']
    df['Year']  = df['Date'].dt.year
    df['Month'] = df['Date'].dt.month
    pivot = df.pivot(index='Year', columns='Month', values='Value')
    pivot.columns = [MONTH_NAMES[m] for m in pivot.columns if m in MONTH_NAMES]
    return pivot


def _shared_z_range(s1: pd.Series, s2: pd.Series | None):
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


def build_sharpe_heatmaps(portfolio_daily_returns: pd.Series,
                           bench_daily_returns: pd.Series | None,
                           bench_name: str | None):
    """
    Build monthly Sharpe ratio heatmaps for portfolio and benchmark.

    Parameters
    ----------
    portfolio_daily_returns : Series of daily % returns
    bench_daily_returns     : Series or None
    bench_name              : str or None – label for the benchmark chart

    Returns
    -------
    (fig_portfolio, fig_benchmark_or_None)
    """
    sharpe_p = _monthly_sharpe(portfolio_daily_returns)
    sharpe_b = _monthly_sharpe(bench_daily_returns) if bench_daily_returns is not None else None

    zmin, zmax = _shared_z_range(sharpe_p, sharpe_b)

    fig_p = _build_single_heatmap(
        _series_to_pivot(sharpe_p),
        "Portfolio – Monthly Sharpe Ratio",
        zmin, zmax,
    )

    fig_b = None
    if sharpe_b is not None:
        fig_b = _build_single_heatmap(
            _series_to_pivot(sharpe_b),
            f"Benchmark ({bench_name}) – Monthly Sharpe Ratio",
            zmin, zmax,
        )

    return fig_p, fig_b
