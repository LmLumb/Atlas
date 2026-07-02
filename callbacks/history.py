"""
callbacks/history.py
--------------------
Callbacks for the Analysis History and Asset Baskets pages:

  • update_history_page   – renders the list of saved backtests, supports deletion
  • update_baskets_page   – renders the list of saved baskets, supports deletion
  • handle_save_basket    – saves current sidebar constituents as a basket
"""

import dash
from dash import html, Input, Output, State, callback
import dash_bootstrap_components as dbc
from dash import ALL
from datetime import datetime

from analysis import (
    get_saved_backtests, delete_backtest,
    get_baskets, delete_basket, save_basket, get_basket_details
)


# ─── History page ─────────────────────────────────────────────────────────────

@callback(
    Output("history-list-container", "children"),
    [Input("url", "pathname"),
     Input({'type': 'del-bt', 'index': ALL}, 'n_clicks')],
)
def update_history_page(pathname, _del_clicks):
    """
    Render the list of saved backtests.
    Deletes a backtest if its trash button was clicked.
    """
    if pathname != "/history":
        return dash.no_update

    ctx = dash.callback_context
    if ctx.triggered and "del-bt" in ctx.triggered[0]['prop_id']:
        bt_id = eval(ctx.triggered[0]['prop_id'].split('.')[0])['index']
        delete_backtest(bt_id)

    backtests = get_saved_backtests()
    if not backtests:
        return dbc.Alert("No saved analyses yet.", color="info")

    return [
        dbc.Card(dbc.CardBody(dbc.Row([
            dbc.Col([
                html.H5(bt['name']),
                html.Small(f"{bt['start_date']} → {bt['end_date']}",
                           className="text-muted"),
            ], width=8),
            dbc.Col([
                dbc.Button("Load", href=f"/?load={bt['id']}",
                           color="primary", size="sm", className="me-2"),
                dbc.Button(html.I(className="bi bi-trash"),
                           id={'type': 'del-bt', 'index': bt['id']},
                           color="danger", outline=True, size="sm"),
            ], width=4),
        ])), className="mb-3")
        for bt in backtests
    ]


# ─── Baskets page ─────────────────────────────────────────────────────────────

# ─── Baskets / Portfolios Management ──────────────────────────────────────────

@callback(
    Output("basket-list-container", "children"),
    [Input("url", "pathname"),
     Input({'type': 'del-basket', 'index': ALL}, 'n_clicks')],
)
def update_portfolios_list(pathname, _del_clicks):
    """Render the visual list of saved portfolios on the management page."""
    if pathname not in ["/", "/baskets"]:
        return dash.no_update

    ctx = dash.callback_context
    if ctx.triggered and "del-basket" in ctx.triggered[0]['prop_id']:
        b_id = eval(ctx.triggered[0]['prop_id'].split('.')[0])['index']
        delete_basket(b_id)

    baskets = get_baskets()
    if not baskets:
        return html.Div("No portfolios saved yet.", className="text-muted small")

    return [
        dbc.Card(dbc.CardBody(dbc.Row([
            dbc.Col([
                html.H6(b['name'], className="fw-bold mb-1"),
                html.Small(f"Bench: {b['benchmark_ticker']} ({b['benchmark_ccy']})", className="text-muted"),
            ], width=7),
            dbc.Col([
                dbc.Button([html.I(className="bi bi-pencil-square me-1"), "Edit"], 
                           id={'type': 'p-edit-btn', 'index': b['id']},
                           color="light", size="sm", className="me-2"),
                dbc.Button(html.I(className="bi bi-trash"),
                           id={'type': 'del-basket', 'index': b['id']},
                           color="danger", outline=True, size="sm"),
            ], width=5, className="text-end"),
        ])), className="border shadow-sm mb-2")
        for b in baskets
    ]

@callback(
    [Output('p-editor-selector', 'options'),
     Output('p-editor-selector', 'value'),
     Output('p-editor-factor-set', 'options')],
    [Input('url', 'pathname'),
     Input({'type': 'p-edit-btn', 'index': ALL}, 'n_clicks')],
    State('p-editor-selector', 'value')
)
def sync_portfolio_selector(pathname, edit_clicks, current_val):
    if pathname not in ["/", "/baskets"]: return dash.no_update, dash.no_update, dash.no_update
    
    ctx = dash.callback_context
    triggered = ctx.triggered[0]['prop_id'] if ctx.triggered else ""
    
    baskets = get_baskets()
    opts = [{"label": b['name'], "value": b['id']} for b in baskets]
    
    # Also get factor sets for the dropdown
    from analysis import _get_connection
    import pandas as pd
    conn = _get_connection()
    df_f = pd.read_sql("SELECT id, name FROM factor_sets ORDER BY name", conn)
    f_opts = [{"label": r['name'], "value": r['id']} for r in df_f.to_dict('records')]
    conn.close()
    
    if "p-edit-btn" in triggered:
        p_id = eval(triggered.split('.')[0])['index']
        return opts, p_id, f_opts
        
    return opts, current_val, f_opts

@callback(
    [Output('p-editor-name', 'value'),
     Output('p-editor-bench-ticker', 'value'),
     Output('p-editor-bench-ccy', 'value'),
     Output('p-editor-factor-set', 'value')],
    Input('p-editor-selector', 'value'),
    prevent_initial_call=True
)
def load_portfolio_metadata(p_id):
    if not p_id: return "", "SPX Index", "USD", None
    details = get_basket_details(p_id)
    # Need name too
    baskets = get_baskets()
    p_name = next((b['name'] for b in baskets if b['id'] == p_id), "")
    return p_name, details['benchmark_ticker'], details['benchmark_ccy'], details.get('factor_set_id')

@callback(
    Output("p-editor-bulk-modal", "is_open"),
    [Input("p-editor-bulk-btn", "n_clicks"),
     Input("p-editor-bulk-apply", "n_clicks")],
    State("p-editor-bulk-modal", "is_open"),
    prevent_initial_call=True
)
def toggle_bulk_modal(n1, n2, is_open):
    return not is_open

@callback(
    Output('p-editor-constituents-container', 'children'),
    [Input('p-editor-selector', 'value'),
     Input('p-editor-add-btn', 'n_clicks'),
     Input('p-editor-bulk-apply', 'n_clicks'),
     Input({'type': 'pe-delete', 'index': ALL}, 'n_clicks')],
    [State('p-editor-constituents-container', 'children'),
     State('p-editor-bulk-input', 'value')],
    prevent_initial_call=False
)
def update_editor_rows(p_id, n_add, n_bulk, n_dels, current_children, bulk_text):
    ctx = dash.callback_context
    triggered = ctx.triggered[0]['prop_id'] if ctx.triggered else ""

    if "pe-delete" in triggered:
        idx = eval(triggered.split('.')[0])['index']
        # Find and remove the row with this index
        new_children = []
        for child in current_children:
            # child is a Row component. We need to check its ID or its children's IDs.
            # Actually, we can check the index in the trigger against the index in the props.
            # But children in State are dictionaries.
            try:
                # The input component has the index. 
                # Row -> Col -> Input
                row_idx = child['props']['children'][0]['props']['children']['props']['id']['index']
                if row_idx != idx:
                    new_children.append(child)
            except (KeyError, TypeError):
                new_children.append(child)
        return new_children if new_children else [_create_p_editor_row()]

    if "p-editor-selector" in triggered or not triggered:
        if p_id:
            details = get_basket_details(p_id)
            return [_create_p_editor_row(c['ticker'], c['weight'], c['currency']) for c in details['constituents']]
        return [_create_p_editor_row()]

    if "p-editor-add-btn" in triggered:
        return (current_children or []) + [_create_p_editor_row()]

    if "p-editor-bulk-apply" in triggered and bulk_text:
        new_rows = []
        # Support tab, semicolon or comma as delimiter
        import re
        lines = bulk_text.strip().split('\n')
        for line in lines:
            # Try to split by common delimiters
            parts = re.split(r'[\t,;]+', line.strip())
            if not parts or not parts[0]: continue
            
            ticker = parts[0].strip().upper()
            weight = 0
            ccy = "USD"
            
            if len(parts) > 1:
                try:
                    weight = float(parts[1].replace('%', '').strip())
                except ValueError:
                    pass
            
            if len(parts) > 2:
                ccy = parts[2].strip().upper()
                if ccy not in ["USD", "EUR", "CHF", "GBP", "JPY", "HKD", "SGD"]:
                    ccy = "USD"
            
            new_rows.append(_create_p_editor_row(ticker, weight, ccy))
        
        # We replace the current content with the pasted content or append?
        # Usually user expects to replace if they paste a whole list, but appending is safer.
        # User said "copier coller les constituent weight et currency", implying a list.
        # Let's append if there are existing rows, or replace if only one empty row.
        if len(current_children) == 1:
            # Check if it's the default empty row
            # This is hard to check perfectly without IDs, but let's just replace if only one row exists and we have new ones.
            return new_rows
        return (current_children or []) + new_rows

    return current_children

@callback(
    Output('p-editor-status', 'children'),
    [Input('p-editor-save-btn', 'n_clicks'),
     Input('p-editor-del-btn', 'n_clicks')],
    [State('p-editor-name', 'value'),
     State('p-editor-bench-ticker', 'value'),
     State('p-editor-bench-ccy', 'value'),
     State({'type': 'pe-ticker', 'index': ALL}, 'value'),
     State({'type': 'pe-weight', 'index': ALL}, 'value'),
     State({'type': 'pe-ccy',    'index': ALL}, 'value'),
     State('p-editor-selector', 'value'),
     State('p-editor-factor-set', 'value')],
    prevent_initial_call=True
)
def handle_portfolio_editor_actions(n_save, n_del, name, b_ticker, b_ccy, t_vals, w_vals, c_vals, p_id, f_set_id):
    ctx = dash.callback_context
    btn_id = ctx.triggered[0]['prop_id']

    if "p-editor-del-btn" in btn_id:
        if p_id:
            delete_basket(p_id)
            return dbc.Alert(f"Portfolio deleted.", color="danger")
        return dash.no_update

    if "p-editor-save-btn" in btn_id:
        if not name: return dbc.Alert("Portfolio name required.", color="warning")
        data = [{'ticker': t.upper(), 'weight': float(w) if w else 0, 'currency': c} for t, w, c in zip(t_vals, w_vals, c_vals) if t]
        if not data: return dbc.Alert("At least one ticker required.", color="warning")
        
        save_basket(name, data, b_ticker, b_ccy, factor_set_id=f_set_id)
        return dbc.Alert(f"Portfolio '{name}' saved!", color="success", duration=2000)

def _create_p_editor_row(ticker="", weight=0, ccy="USD"):
    import uuid
    idx = str(uuid.uuid4())
    return dbc.Row([
        dbc.Col(dbc.Input(placeholder="Ticker", value=ticker, id={'type': 'pe-ticker', 'index': idx}, size="sm"), width=5),
        dbc.Col(dbc.Input(placeholder="Weight", value=weight, type="number", id={'type': 'pe-weight', 'index': idx}, size="sm"), width=3),
        dbc.Col(dbc.Select(options=[{"label": c, "value": c} for c in ["USD", "EUR", "CHF", "GBP", "JPY", "HKD", "SGD"]], 
                           value=ccy, id={'type': 'pe-ccy', 'index': idx}, size="sm"), width=3),
        dbc.Col(html.I(className="bi bi-trash text-danger", id={'type': 'pe-delete', 'index': idx}, style={"cursor": "pointer"}), width=1, className="align-self-center")
    ], className="mb-2 g-2")


# ─── Sidebar Sync ─────────────────────────────────────────────────────────────

@callback(
    Output("save-status", "children", allow_duplicate=True),
    Input("btn-save-basket", "n_clicks"),
    [State({'type': 'ticker-field', 'index': ALL}, 'value'),
     State({'type': 'weight-field', 'index': ALL}, 'value'),
     State({'type': 'ccy-field',    'index': ALL}, 'value'),
     State("benchmark-ticker",      "value"),
     State("benchmark-ccy",         "value"),
     State("bt-name-input",         "value"),
     State("sidebar-factor-selector", "value")],
    prevent_initial_call=True,
)
def handle_save_portfolio_from_sidebar(n_clicks, t_values, w_values, ccy_values, b_ticker, b_ccy, name, f_set_id):
    """Save the current sidebar constituents and benchmark as a reusable Portfolio."""
    if not name:
        return dbc.Alert("Please enter a name.", color="warning")

    data = [
        {'ticker': t.upper(), 'weight': float(w) if w else 0, 'currency': c}
        for t, w, c in zip(t_values, w_values, ccy_values)
        if t
    ]
    if not data:
        return dbc.Alert("No valid tickers to save.", color="warning")

    save_basket(name, data, b_ticker, b_ccy, factor_set_id=f_set_id)
    return dbc.Alert(f"Portfolio '{name}' saved!", color="info", duration=2000)
