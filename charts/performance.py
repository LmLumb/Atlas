"""
charts/performance.py
---------------------
Builds the main performance line chart: all constituents + portfolio + benchmark,
rebased to 100 in the user's chosen base currency.
"""

import plotly.express as px


CHART_LAYOUT_DEFAULTS = dict(
    font_family="Inter",
    title_font_size=20,
    hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=None),
    margin=dict(t=80, b=40, l=40, r=40),
    xaxis=dict(showgrid=True, gridcolor='#f1f5f9'),
    yaxis=dict(showgrid=True, gridcolor='#f1f5f9'),
    paper_bgcolor='rgba(0,0,0,0)',
    plot_bgcolor='rgba(0,0,0,0)',
)


def build_performance_chart(rebased_df, portfolio_val, bench_val,
                             base_ccy, up_bench, show_constituents, rpl_val=None):
    """
    Build the rebased-100 performance line chart.

    Parameters
    ----------
    rebased_df       : DataFrame, each column is a ticker rebased to 100
    portfolio_val    : Series, weighted portfolio rebased to 100
    bench_val        : Series or None, benchmark rebased to 100
    base_ccy         : str, display currency label
    up_bench         : str or None, benchmark ticker name
    show_constituents: bool, whether to plot individual tickers
    rpl_val          : Series or None, dynamic basket RPL rebased to 100

    Returns
    -------
    plotly Figure
    """
    import pandas as pd

    plot_rows = []

    # Individual constituents
    for ticker in rebased_df.columns:
        if ticker == up_bench or "CURNCY" in ticker:
            continue
        if rebased_df[ticker].isnull().all():
            continue
        tmp = rebased_df[ticker].reset_index()
        tmp.columns = ['Date', 'Price']
        tmp['Ticker'] = ticker
        plot_rows.append(tmp)

    # Weighted portfolio line
    if not portfolio_val.empty:
        p = portfolio_val.reset_index()
        p.columns = ['Date', 'Price']
        p['Ticker'] = 'PORTFOLIO'
        plot_rows.append(p)

    # Benchmark line
    if bench_val is not None:
        b = bench_val.reset_index()
        b.columns = ['Date', 'Price']
        b['Ticker'] = f"BENCH: {up_bench}"
        plot_rows.append(b)

    # ISIN RPL Line
    if rpl_val is not None and not rpl_val.empty:
        r = rpl_val.reset_index()
        r.columns = ['Date', 'Price']
        r['Ticker'] = 'ISIN RPL (NAV)'
        plot_rows.append(r)

    data = pd.concat(plot_rows) if plot_rows else pd.DataFrame()

    fig = px.line(
        data, x='Date', y='Price', color='Ticker',
        title=f"Portfolio Performance ({base_ccy} Rebased 100)",
        template="plotly_white",
        color_discrete_map={'PORTFOLIO': '#000000', f"BENCH: {up_bench}": '#ff4d4d', 'ISIN RPL (NAV)': '#10b981'},
        color_discrete_sequence=px.colors.qualitative.G10,
    )
    fig.update_layout(**CHART_LAYOUT_DEFAULTS)

    # Hide individual stocks by default (keep Portfolio, Benchmark, and RPL visible)
    fig.for_each_trace(
        lambda t: t.update(visible="legendonly") 
        if t.name not in ["PORTFOLIO", f"BENCH: {up_bench}", "ISIN RPL (NAV)"] 
        else ()
    )

    return fig
