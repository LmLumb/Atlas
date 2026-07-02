"""
callbacks/backtest.py
---------------------
Refactored to support full persistence. 
Analysis runs ONLY on button click.
UI renders from dcc.Store on page load.
"""

import dash
from dash import html, dcc, Input, Output, State, callback, no_update, dash_table
import dash_ag_grid as dag
import dash_bootstrap_components as dbc
import pandas as pd
import numpy as np
from dash import ALL
from datetime import datetime
import plotly.graph_objects as go

from analysis import run_analysis, get_default_factor_set, get_saved_backtests, load_backtest_details
from charts.performance        import build_performance_chart
from charts.drawdown           import build_drawdown_chart
from charts.volatility         import build_volatility_chart
from charts.heatmap_returns    import build_returns_heatmaps
from charts.heatmap_volatility import build_volatility_heatmaps
from charts.heatmap_sharpe     import build_sharpe_heatmaps
from charts.correlation        import build_static_correlation_matrix
from charts.factor_regression  import run_factor_regression, run_benchmark_regression
from charts.risk_contribution  import build_risk_contribution_chart
from charts.risk_analytics     import calculate_risk_metrics, _build_var_table

# ─── Helpers: UI Elements ───────────────────────────────────────────────────
from layout.backtest_ui import _render_complete_dashboard, _render_bloomberg_logs
# ─── Callback 1: Data Processing (Triggers on Button Click) ──────────────────

@callback(
    [Output("full-data-store", "data"),
     Output("status-message", "children"),
     Output("bbg-monitor-logs", "children"),
     Output("url", "pathname", allow_duplicate=True)],
    [Input("btn-process", "n_clicks"),
     Input("btn-refresh-page", "n_clicks")],
    [State({'type': 'ticker-field',  'index': ALL}, 'value'),
     State({'type': 'weight-field',  'index': ALL}, 'value'),
     State({'type': 'ccy-field',     'index': ALL}, 'value'),
     State("base-currency",          "value"),
     State("date-picker-range",      "start_date"),
     State("date-picker-range",      "end_date"),
     State("benchmark-ticker",       "value"),
     State("benchmark-ccy",          "value"),
     State("factor-store",           "data"),
     State("basket-selector",        "value"),
     State("url",                    "search"),
     State("sidebar-factor-selector", "value")],
    prevent_initial_call=True,
)
def process_analysis_on_click(n_clicks, n_clicks_refresh, t_values, w_values, ccy_values,
                              base_ccy, start_date, end_date,
                              bench_ticker, bench_ccy, factor_data, basket_id, url_search, factor_set_id):
    ctx = dash.callback_context
    triggered_id = ctx.triggered[0]['prop_id'].split('.')[0] if ctx.triggered else None
    
    if not n_clicks and not n_clicks_refresh:
        return no_update, no_update, no_update, no_update
    periodicity = "D"

    if not basket_id and url_search and "?portfolio=" in url_search:
        try:
            basket_id = int(url_search.split("portfolio=")[1].split("&")[0])
        except: pass

    if basket_id:
        try:
            basket_id = int(basket_id)
        except: pass

    valid_assets = [
        {'ticker': t.strip().upper(), 'weight': float(w) if w is not None else 0, 'currency': c}
        for t, w, c in zip(t_values, w_values, ccy_values) if t and t.strip()
    ]
    if not valid_assets:
        return None, dbc.Alert("Please enter at least one ticker.", color="warning"), [html.Div("> ERROR: No tickers")], no_update

    try:
        up_bench = bench_ticker.strip().upper() if bench_ticker else None
        active_factors = factor_data if factor_data else get_default_factor_set()
        
        tickers_to_fetch = [a['ticker'] for a in valid_assets]
        if up_bench: tickers_to_fetch.append(up_bench)
        for f in active_factors:
            for key in ['ticker_num', 'ticker_den']:
                tk = f.get(key, '').strip().upper()
                if tk and tk != '1' and tk not in tickers_to_fetch: 
                    tickers_to_fetch.append(tk)

        from analysis import get_fx_mappings
        fx_map = get_fx_mappings()
        
        for asset in valid_assets:
            if asset['currency'] != base_ccy:
                fx = fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY")
                if fx not in tickers_to_fetch: tickers_to_fetch.append(fx)
        if up_bench and bench_ccy != base_ccy:
            fx = fx_map.get(bench_ccy, f"{bench_ccy}{base_ccy} CURNCY")
            if up_bench in tickers_to_fetch: tickers_to_fetch.append(fx)

        results, logs = run_analysis(tickers_to_fetch, start_date, end_date, periodicity)
        if results is None: return None, dbc.Alert("No data found.", color="warning"), _render_bloomberg_logs(logs), no_update

        from analysis import _get_connection
        is_dynamic = False
        if basket_id:
            conn = _get_connection()
            res = conn.execute("SELECT is_dynamic FROM baskets WHERE id = ?", (basket_id,)).fetchone()
            conn.close()
            if res and res[0]:
                is_dynamic = True

        store_data = {
            'results': results,
            'metadata': {
                'valid_assets': valid_assets,
                'base_ccy': base_ccy,
                'bench_ticker': up_bench,
                'bench_ccy': bench_ccy,
                'active_factors': active_factors,
                'timestamp': datetime.now().isoformat(),
                'is_dynamic': is_dynamic,
                'basket_id': basket_id
            }
        }

        if basket_id:
            from analysis import save_backtest
            bt_id = save_backtest(
                name=f"Auto-save: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                start_date=start_date,
                end_date=end_date,
                periodicity=periodicity,
                ticker_data=valid_assets,
                basket_id=basket_id,
                base_ccy=base_ccy,
                bench_ticker=up_bench,
                bench_ccy=bench_ccy,
                factor_set_id=factor_set_id
            )
            store_data['metadata']['bt_id'] = bt_id

        return store_data, dbc.Alert("Analysis complete!", color="success"), _render_bloomberg_logs(logs), "/monitoring"

    except Exception as e:
        import traceback; traceback.print_exc()
        return None, dbc.Alert(f"Error: {e}", color="danger"), [html.Div(f"> ERROR: {e}")], no_update


# ─── Callback 2: UI Rendering (Triggers on Store Change or Page Load) ─────────

@callback(
    [Output("monitoring-main-content", "children"),
     Output("monitoring-portfolio-title", "children"),
     Output("monitoring-portfolio-subtitle", "children")],
    [Input("full-data-store", "data"),
     Input("url", "pathname"),
     Input("basket-selector", "value")],
)
def render_analysis_results(store_data, pathname, basket_id):
    if pathname != "/monitoring":
        return dash.no_update, dash.no_update, dash.no_update

    if not store_data:
        return html.Div([
            dbc.Alert("Initializing analysis...", color="light")
        ]), "Loading Strategy", "Syncing with database..."

    results = store_data.get('results')
    meta = store_data.get('metadata')
    
    if not results or not meta:
        return html.Div([
            dbc.Alert("No analysis data found.", color="warning")
        ]), "No Data", "Check configuration"

    from analysis import get_baskets
    baskets = get_baskets()
    p_name = next((b['name'] for b in baskets if b['id'] == basket_id), "Ad-hoc Strategy")
    
    timestamp = meta.get('timestamp', 'Now')
    if 'T' in timestamp:
        timestamp = timestamp.split('T')[1][:5]
    elif ' ' in timestamp:
        timestamp = timestamp.split(' ')[1][:5]

    bt_id = meta.get('bt_id', 'Live')
    bench = meta.get('bench_ticker', 'N/A')
    factors = meta.get('active_factors', [])
    factor_count = len(factors)
    
    subtitle = f"Run ID: {bt_id} | Benchmark: {bench} | Factors: {factor_count} | Ran: {timestamp}"
    title_children = p_name
    
    return _render_complete_dashboard(results, meta, basket_id), title_children, subtitle


# ─── History Loader Logic ───────────────────────────────────────────────────

@callback(
    Output("history-loader-dropdown", "options"),
    [Input("url", "pathname"),
     Input("basket-selector", "value")]
)
def populate_history_loader(pathname, basket_id):
    if pathname != "/monitoring": return []
    history = get_saved_backtests(basket_id)
    return [{"label": f"{h['created_at']} - {h['name']}", "value": h['id']} for h in history]


@callback(
    [Output("full-data-store", "data", allow_duplicate=True),
     Output("status-message", "children", allow_duplicate=True)],
    Input("history-loader-dropdown", "value"),
    prevent_initial_call=True
)
def load_historical_run_into_store(run_id):
    if not run_id: return no_update, no_update
    
    try:
        from analysis import load_backtest_results
        bt_data = load_backtest_results(int(run_id))
        store_data = {
            'results': bt_data['results'],
            'metadata': bt_data['metadata']
        }
        ts = bt_data['metadata'].get('timestamp', '')
        return store_data, dbc.Alert(f"Loaded historical run from {ts}", color="info", duration=2000)
    except Exception as e:
        return no_update, dbc.Alert(f"Error loading run: {e}", color="danger")

