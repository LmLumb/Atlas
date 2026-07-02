"""
charts/correlation.py
---------------------
Two correlation chart builders:

1. build_static_correlation_matrix
   Full-period symmetric correlation matrix shown immediately after a backtest.

2. build_rolling_correlation_chart
   Rolling 3-month (63-day) pairwise correlation chart, triggered when the
   user clicks on a cell in the static matrix.
"""

import pandas as pd
import plotly.express as px


ROLLING_WINDOW = 63   # ≈ 3 calendar months in trading days
WINDOW_6M_DAYS = 180  # ≈ 6 calendar months in calendar days


def build_static_correlation_matrix(price_df: pd.DataFrame):
    """
    Build a full-period symmetric correlation matrix from a wide price DataFrame.

    Parameters
    ----------
    price_df : DataFrame with dates as index and tickers as columns (raw prices)

    Returns
    -------
    plotly Figure, or None if fewer than 2 tickers are present
    """
    returns = price_df.pct_change().dropna()

    if len(returns) <= 1 or len(price_df.columns) <= 1:
        return None

    corr = returns.corr()

    fig = px.imshow(
        corr,
        text_auto=".2f",
        x=corr.columns,
        y=corr.columns,
        color_continuous_scale='RdBu_r',
        zmin=-1, zmax=1,
        title="Intra-Portfolio Correlation Matrix",
        aspect="auto",
    )
    fig.update_layout(
        height=700,
        font_family="Inter",
        title_font_size=18,
        margin=dict(l=20, r=20, t=60, b=20),
        xaxis_showgrid=False,
        yaxis_showgrid=False,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
    )
    return fig


def build_rolling_correlation_chart(price_df: pd.DataFrame,
                                     ticker_a: str, ticker_b: str):
    """
    Build a rolling 3M correlation line chart between two tickers.
    Used when the user clicks on a cell in the static correlation matrix.

    Parameters
    ----------
    price_df : DataFrame with dates as index and tickers as columns
    ticker_a : str – first ticker (x-axis of the matrix click)
    ticker_b : str – second ticker (y-axis of the matrix click)

    Returns
    -------
    plotly Figure, or None if tickers are missing / identical
    """
    if ticker_a == ticker_b:
        return None
    if ticker_a not in price_df.columns or ticker_b not in price_df.columns:
        return None

    returns = price_df[[ticker_a, ticker_b]].pct_change().dropna()
    rolling_corr = returns[ticker_a].rolling(window=ROLLING_WINDOW).corr(returns[ticker_b])

    plot_data = rolling_corr.reset_index()
    plot_data.columns = ['Date', 'Correlation']

    fig = px.line(
        plot_data, x='Date', y='Correlation',
        title=f"Rolling 3M Correlation: {ticker_a} vs {ticker_b}",
        template="plotly_white",
    )
    fig.add_hline(y=0, line_dash="dash", line_color="gray")
    fig.update_yaxes(range=[-1.1, 1.1])

    return fig


def build_windowed_correlation_matrix(price_df: pd.DataFrame,
                                       selected_date: str,
                                       exclude_ticker: str | None = None):
    """
    Build a 6-month rolling correlation matrix ending at `selected_date`.
    Used by the interactive date-picker in the correlation section.

    Parameters
    ----------
    price_df       : DataFrame with dates as index, tickers as columns
    selected_date  : ISO date string ('YYYY-MM-DD')
    exclude_ticker : ticker to remove (e.g. the benchmark)

    Returns
    -------
    plotly Figure
    """
    end_dt   = pd.to_datetime(selected_date)
    start_dt = end_dt - pd.Timedelta(days=WINDOW_6M_DAYS)

    cols = [c for c in price_df.columns if c != exclude_ticker]
    window_df = price_df.loc[start_dt:end_dt, cols].pct_change().dropna()

    if len(window_df) < 10:
        return px.imshow([[0]], title="Not enough data for this date")

    corr = window_df.corr()

    fig = px.imshow(
        corr,
        text_auto=".2f",
        x=corr.columns,
        y=corr.columns,
        color_continuous_scale='RdBu_r',
        zmin=-1, zmax=1,
        title=f"Correlation Matrix: {end_dt.strftime('%d.%m.%Y')}",
        aspect="auto",
    )
    fig.update_layout(
        height=700,
        font_family="Inter",
        title_font_size=18,
        margin=dict(l=20, r=20, t=60, b=20),
        xaxis_showgrid=False,
        yaxis_showgrid=False,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
    )
    return fig
