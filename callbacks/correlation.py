"""
callbacks/correlation.py
------------------------
Two correlation-related callbacks:

1. update_corr_matrix
   Redraws the 6-month rolling correlation matrix when the user moves
   the date picker in the "Intra-Portfolio Dynamics" section.

2. show_corr_evolution
   Opens a modal with a rolling 3-month pairwise correlation line chart
   when the user clicks on a cell in the matrix.
"""

import dash
from dash import dcc, Input, Output, State, callback
import pandas as pd

from charts.correlation import build_windowed_correlation_matrix, build_rolling_correlation_chart


@callback(
    Output("corr-matrix-graph", "figure"),
    Input("corr-date-picker",   "date"),
    [State("full-data-store",   "data"),
     State("benchmark-ticker",  "value"),
     State("ticker-store",     "data")],
)
def update_corr_matrix(selected_date, price_data, bench_ticker, ticker_data):
    """
    Redraw the 6M rolling correlation matrix for the chosen end date.
    Only includes stocks from the portfolio basket.
    """
    if not selected_date or not price_data:
        return dash.no_update

    # Extract results if price_data is a dict (new format)
    results = price_data.get('results', price_data) if isinstance(price_data, dict) else price_data
    if not results: return dash.no_update

    df = pd.DataFrame(results)
    df['Date'] = pd.to_datetime(df['Date'])
    
    # Pivot to get Tickers as columns
    price_df = df.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
    price_df.index = pd.to_datetime(price_df.index)

    # Filter: Only keep tickers that are in the current basket
    basket_tickers = [item['ticker'].upper() for item in ticker_data if item.get('ticker')]
    cols_to_keep = [c for c in price_df.columns if c.upper() in basket_tickers]
    price_df_filtered = price_df[cols_to_keep]

    return build_windowed_correlation_matrix(price_df_filtered, selected_date)


@callback(
    [Output("corr-evolution-modal",  "is_open"),
     Output("corr-modal-title",      "children"),
     Output("corr-evolution-chart",  "figure")],
    Input("corr-matrix-graph", "clickData"),
    State("full-data-store",   "data"),
    prevent_initial_call=True,
)
def show_corr_evolution_modal(click_data, price_data):
    """
    Open a modal showing the rolling 3M pairwise correlation chart for the
    pair of tickers the user clicked in the correlation matrix.
    """
    if not click_data or not price_data:
        return dash.no_update, "", dash.no_update

    point    = click_data['points'][0]
    ticker_a = point['x']
    ticker_b = point['y']

    # Ignore diagonal cells
    if ticker_a == ticker_b or point.get('z') is None:
        return dash.no_update, "", dash.no_update

    # Extract results if price_data is a dict (new format)
    results = price_data.get('results', price_data) if isinstance(price_data, dict) else price_data
    if not results: return dash.no_update, "", dash.no_update

    df = pd.DataFrame(results)
    df['Date'] = pd.to_datetime(df['Date'])
    
    # Pivot to get Tickers as columns
    price_df = df.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
    price_df.index = pd.to_datetime(price_df.index)

    fig = build_rolling_correlation_chart(price_df, ticker_a, ticker_b)

    if fig is None:
        return dash.no_update, "", dash.no_update

    title = f"Historical Correlation Analysis: {ticker_a} vs {ticker_b}"
    return True, title, fig
