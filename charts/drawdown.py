"""
charts/drawdown.py
------------------
Builds the drawdown comparison chart between portfolio and benchmark.
Also computes the maximum drawdown scalar used in the summary cards.
"""

import pandas as pd
import plotly.express as px


def _compute_drawdown(series: pd.Series) -> pd.Series:
    """Return the underwater equity curve (drawdown in %) for a given price series."""
    rolling_max = series.cummax()
    return (series / rolling_max - 1) * 100


def build_drawdown_chart(portfolio_val: pd.Series,
                          bench_val: pd.Series | None):
    """
    Build the drawdown line chart.

    Parameters
    ----------
    portfolio_val : Series, portfolio value series (rebased 100)
    bench_val     : Series or None, benchmark value series

    Returns
    -------
    (fig, max_drawdown_float)
    """
    dd_portfolio  = _compute_drawdown(portfolio_val)
    max_drawdown  = dd_portfolio.min()

    plot_rows = dd_portfolio.reset_index()
    plot_rows.columns = ['Date', 'Drawdown']
    plot_rows['Source'] = 'PORTFOLIO'

    if bench_val is not None:
        dd_bench = _compute_drawdown(bench_val)
        tmp = dd_bench.reset_index()
        tmp.columns = ['Date', 'Drawdown']
        tmp['Source'] = 'BENCHMARK'
        plot_rows = pd.concat([plot_rows, tmp])

    fig = px.line(
        plot_rows, x='Date', y='Drawdown', color='Source',
        title="Drawdown Comparison (%)",
        color_discrete_map={'PORTFOLIO': '#000000', 'BENCHMARK': '#ff4d4d'},
    )
    fig.update_traces(fill='tozeroy')

    return fig, max_drawdown
