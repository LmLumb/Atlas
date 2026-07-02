"""
callbacks/navigation.py
-----------------------
Routing & date-range callbacks:
  • URL → page content
  • URL → enable/disable "Run Backtest" button
  • Period shortcut buttons (1M / 1Y / 3Y / 5Y) → date picker
  • URL search params (?load=<id>) → restore a saved backtest into the sidebar
"""

import sqlite3
import dash
from dash import Input, Output, State, callback
import pandas as pd
from datetime import datetime
from dateutil.relativedelta import relativedelta

from analysis import load_backtest_details
from layout.pages import lobby_page, monitoring_page, viewer_page, baskets_page, factors_page


@callback(
    Output("page-content", "children"),
    Input("url", "pathname"),
)
def render_page(pathname: str):
    """Swap the main content area based on the current URL path."""
    if pathname == "/viewer":     return viewer_page()
    if pathname == "/baskets":    return baskets_page()
    if pathname == "/factors":    return factors_page()
    if pathname == "/monitoring": return monitoring_page()
    return lobby_page()


@callback(
    Output("btn-process", "disabled"),
    Input("url", "pathname"),
)
def toggle_run_button(pathname: str):
    """The 'Run Backtest' button is active on setup and monitoring pages."""
    return pathname not in ["/", "/monitoring"]



@callback(
    [Output("date-picker-range", "start_date"),
     Output("date-picker-range", "end_date")],
    [Input("btn-1m", "n_clicks"), Input("btn-1y", "n_clicks"),
     Input("btn-3y", "n_clicks"), Input("btn-5y", "n_clicks")],
    prevent_initial_call=True,
)
def set_date_range_from_shortcut(*_):
    """Map period shortcut buttons to concrete start/end dates."""
    ctx = dash.callback_context
    if not ctx.triggered:
        return dash.no_update, dash.no_update

    btn_id   = ctx.triggered[0]["prop_id"].split(".")[0]
    end_date = datetime.now()

    OFFSETS = {
        "btn-1m": relativedelta(months=1),
        "btn-1y": relativedelta(years=1),
        "btn-3y": relativedelta(years=3),
        "btn-5y": relativedelta(years=5),
    }

    if btn_id not in OFFSETS:
        return dash.no_update, dash.no_update

    start_date = end_date - OFFSETS[btn_id]
    return start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d')


@callback(
    [Output("ticker-store",       "data",       allow_duplicate=True),
     Output("date-picker-range",  "start_date", allow_duplicate=True),
     Output("date-picker-range",  "end_date",   allow_duplicate=True),
     Output("basket-selector",    "value",      allow_duplicate=True),
     Output("benchmark-ticker",   "value",      allow_duplicate=True),
     Output("benchmark-ccy",      "value",      allow_duplicate=True),
     Output("sidebar-factor-selector", "value", allow_duplicate=True),
     Output("full-data-store",    "data",       allow_duplicate=True),
     Output("dynamic-dates-info", "children",   allow_duplicate=True)],
    Input("url", "search"),
    prevent_initial_call=True,
)
def handle_url_load_params(search: str):
    """
    Handles ?portfolio=<id> (for saved asset baskets).
    Automatically loads the last run if available.
    """
    if not search:
        return [dash.no_update]*9

    from analysis import get_basket_details, get_last_backtest_for_basket, load_backtest_results

    # Load a saved Portfolio (Basket) for monitoring
    if "?portfolio=" in search:
        try:
            p_id = int(search.split("portfolio=")[1].split("&")[0])
            details = get_basket_details(p_id)
            
            # Check for last backtest
            last_bt_id = get_last_backtest_for_basket(p_id)
            store_data = None
            
            # Default state from Portfolio definition
            from datetime import datetime
            from dateutil.relativedelta import relativedelta
            from analysis import get_default_factor_set, get_factor_sets
            
            start_date = (datetime.now() - relativedelta(years=1)).strftime('%Y-%m-%d')
            end_date = (pd.Timestamp.now() - pd.tseries.offsets.BDay(1)).strftime('%Y-%m-%d')
            bench_ticker = (details.get('benchmark_ticker') or "").strip() or "SPX INDEX"
            bench_ccy = details['benchmark_ccy']
            
            # Use basket's factor set, or global default if none
            factor_set_id = details['factor_set_id']
            if factor_set_id is None:
                sets = get_factor_sets()
                default_set = next((s for s in sets if s['is_default']), None)
                factor_set_id = default_set['id'] if default_set else None

            if last_bt_id:
                # Load the full results snapshot
                bt_data = load_backtest_results(last_bt_id)
                store_data = {
                    'results': bt_data['results'],
                    'metadata': bt_data['metadata']
                }
                # Sync UI controls with the saved run's parameters
                start_date = bt_data['params']['start_date']
                end_date = (pd.Timestamp.now() - pd.tseries.offsets.BDay(1)).strftime('%Y-%m-%d')
                bench_ticker = (bt_data['metadata'].get('bench_ticker') or "").strip() or "SPX INDEX"
                bench_ccy = bt_data['metadata']['bench_ccy']
                factor_set_id = bt_data['metadata'].get('factor_set_id')

            dates_info = ""
            if details.get('is_dynamic'):
                from analysis import _get_connection
                conn = _get_connection()
                res = conn.execute("SELECT MIN(date), MAX(date) FROM dynamic_basket_weights WHERE basket_id = ?", (p_id,)).fetchone()
                conn.close()
                if res and res[0] and res[1]:
                    dates_info = f"Weights available: {res[0]} to {res[1]}"
                else:
                    dates_info = "No weights available yet."

            return (
                details['constituents'], 
                start_date, end_date, 
                p_id, 
                bench_ticker, 
                bench_ccy,
                factor_set_id,
                store_data,
                dates_info
            )
        except Exception as e: 
            print(f"Error loading portfolio params: {e}")
            return [dash.no_update]*9

    return [dash.no_update]*8
