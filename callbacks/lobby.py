"""
callbacks/lobby.py
------------------
Renders the grid of portfolios on the home page with expandable editors.
"""

import dash
from dash import html, dcc, Input, Output, State, callback, MATCH, ALL
import dash_bootstrap_components as dbc
from analysis import get_baskets, get_basket_details, save_basket
from analysis import _get_connection
import pandas as pd

@callback(
    Output("lobby-portfolio-grid", "children"),
    [Input("url", "pathname"),
     Input("btn-modal-create-p", "n_clicks"),
     Input("btn-confirm-delete", "n_clicks")],
)
def render_lobby_grid(pathname, create_clicks, delete_clicks):
    if pathname != "/":
        return dash.no_update

    baskets = get_baskets()
    
    # Fetch factor models for the dropdown
    conn = _get_connection()
    df_f = pd.read_sql("SELECT id, name FROM factor_sets ORDER BY name", conn)
    f_opts = [{"label": r['name'], "value": r['id']} for r in df_f.to_dict('records')]
    conn.close()

    fixed_cards = []
    dynamic_cards = []
    
    for b in baskets:
        details = get_basket_details(b['id'])
        constituents = details.get('constituents', [])
        
        is_disabled = b.get('is_dynamic', False)
        
        # Create rows for constituents
        const_rows = []
        for i, c in enumerate(constituents):
            const_rows.append(dbc.Row([
                dbc.Col(dbc.Input(value=c['ticker'], size="sm", id={'type': 'card-pe-ticker', 'index': b['id'], 'row_id': i}, disabled=is_disabled), width=5),
                dbc.Col(dbc.Input(value=c['weight'], type="number", size="sm", id={'type': 'card-pe-weight', 'index': b['id'], 'row_id': i}, disabled=is_disabled), width=4),
                dbc.Col(dbc.Input(value=c['currency'], size="sm", id={'type': 'card-pe-ccy', 'index': b['id'], 'row_id': i}, disabled=is_disabled), width=3),
            ], className="mb-1 g-1"))

        card_style = {}
        if b.get('is_dynamic'):
            card_style = {"backgroundColor": "#f4f7fa"} # Light blue-gray tint
            
        card = html.Div(
            dbc.Card([
                dbc.CardBody([
                    html.Div([
                        dbc.Row([
                            dbc.Col([
                                # Removed briefcase icon
                                html.H5(b['name'], className="card-title d-inline-block align-middle mb-0 fw-bold"),
                            ], width=10),
                            dbc.Col([
                                dbc.Button(html.I(className="bi bi-chevron-down"),
                                           id={'type': 'expand-btn', 'index': b['id']},
                                           color="link", className="p-0 text-muted", style={"fontSize": "1.2rem", "float": "right"}),
                            ], width=2),
                        ], className="align-items-center"),
                    ], className="mb-3"),
                    
                    html.P([
                        html.Small("Benchmark: ", className="text-muted"),
                        html.Span(f"{b.get('benchmark_ticker', 'N/A')} ({b.get('benchmark_ccy', 'USD')})", className="fw-bold")
                    ], className="mb-2"),
                    
                    html.P([
                        html.Small("ISIN: ", className="text-muted"),
                        html.Span(b.get('isin', 'N/A'), className="fw-bold")
                    ], className="mb-4") if b.get('is_dynamic') else html.P([], className="mb-4"),
                    
                    # Removed speedometer icon from button
                    dbc.Button("Enter Monitoring",
                               href=f"/monitoring?portfolio={b['id']}", 
                               color="primary", className="w-100 shadow-sm mb-3"),
                    
                    dbc.Collapse([
                        html.Hr(className="my-3"),
                        dbc.Row([
                            dbc.Col(html.Label("Edit Portfolio", className="small fw-bold text-muted mb-0"), width=8),
                            dbc.Col(dbc.Button("Delete", id={'type': 'delete-btn', 'index': b['id']}, color="danger", size="sm", className="float-end"), width=4),
                        ], className="align-items-center mb-2"),
                        
                        # Fields
                        html.Label("Strategy Name", className="small fw-bold text-muted mb-1", style={"fontSize": "11px"}),
                        dbc.Input(id={'type': 'card-p-name', 'index': b['id']}, value=b['name'], size="sm", className="mb-2"),
                        
                        html.Label("Benchmark", className="small fw-bold text-muted mb-1", style={"fontSize": "11px"}),
                        dbc.Input(id={'type': 'card-p-bench', 'index': b['id']}, value=b.get('benchmark_ticker', 'SPX Index'), size="sm", className="mb-2"),
                        
                        html.Label("Risk Factors Model", className="small fw-bold text-muted mb-1", style={"fontSize": "11px"}),
                        dcc.Dropdown(id={'type': 'card-p-factors', 'index': b['id']}, options=f_opts, value=details.get('factor_set_id'), className="mb-2"),
                        
                        html.Label("Constituents (Ticker, Weight, Ccy)", className="small fw-bold text-muted mb-1 d-block", style={"fontSize": "11px"}),
                        html.Div(const_rows, className="mb-3"),
                        
                        # Removed save icon
                        dbc.Button("Save Changes",
                                   id={'type': 'card-p-save', 'index': b['id']},
                                   color="success", size="sm", className="w-100 mb-2", disabled=is_disabled),
                        
                        dbc.Button([html.I(className="bi bi-cloud-arrow-down-fill me-2"), "Rattrapage UBS"],
                                   id={'type': 'ubs-catchup-btn', 'index': b['id']},
                                   color="info", outline=True, size="sm", className="w-100 mb-2",
                                   style={"display": "block"} if (b.get('is_dynamic') and b.get('issuer_name') == 'UBS') else {"display": "none"}),
                        
                        html.Div(id={'type': 'card-p-status', 'index': b['id']}, className="mt-2")
                        
                    ], id={'type': 'collapse-editor', 'index': b['id']}, is_open=False),
                    
                ], className="p-4 d-flex flex-column")
            ], className="border-0 shadow-sm lobby-card hover-lift h-100", style=card_style),
            style={"minWidth": "380px", "maxWidth": "380px", "flex": "0 0 auto"}
        )
        
        if b.get('is_dynamic'):
            dynamic_cards.append(card)
        else:
            fixed_cards.append(card)

    # Add the "+" card for creating a new portfolio
    plus_card = html.Div(
        dbc.Card([
            dbc.CardBody([
                dbc.Button(html.I(className="bi bi-plus-lg", style={"fontSize": "3rem"}),
                           id="btn-open-create-modal", color="link", className="text-muted p-0 m-auto d-flex justify-content-center align-items-center w-100 h-100"),
            ], className="d-flex h-100 p-0")
        ], className="border-0 shadow-sm lobby-card hover-lift h-100", style={"borderStyle": "dashed", "borderWidth": "2px", "borderColor": "#dee2e6", "minHeight": "150px"}),
        style={"minWidth": "380px", "maxWidth": "380px", "flex": "0 0 auto"}
    )
    
    scroll_style = {
        "display": "flex",
        "flexDirection": "row",
        "flexWrap": "nowrap",
        "overflowX": "auto",
        "gap": "20px",
        "paddingBottom": "12px",
        "paddingTop": "4px",
    }

    return html.Div([
        html.Div([
            html.H5("Portfolio", className="fw-bold text-muted mb-2"),
            html.Div(dynamic_cards, style=scroll_style)
        ], className="mb-4") if dynamic_cards else html.Div(),
        
        html.Div([
            html.H5("Backtest", className="fw-bold text-muted mb-2"),
            html.Div(fixed_cards, style=scroll_style)
        ], className="mb-4"),
        
        html.Div([
            html.H5("Actions", className="fw-bold text-muted mb-2"),
            html.Div([plus_card], style=scroll_style)
        ], className="mb-5")
    ])

@callback(
    Output({'type': 'collapse-editor', 'index': MATCH}, 'is_open'),
    Input({'type': 'expand-btn', 'index': MATCH}, 'n_clicks'),
    State({'type': 'collapse-editor', 'index': MATCH}, 'is_open'),
    prevent_initial_call=True
)
def toggle_card_collapse(n_clicks, is_open):
    if n_clicks:
        return not is_open
    return is_open

@callback(
    Output({'type': 'card-p-status', 'index': MATCH}, 'children'),
    Input({'type': 'card-p-save', 'index': MATCH}, 'n_clicks'),
    [State({'type': 'card-p-name', 'index': MATCH}, 'value'),
     State({'type': 'card-p-bench', 'index': MATCH}, 'value'),
     State({'type': 'card-p-factors', 'index': MATCH}, 'value'),
     State({'type': 'card-pe-ticker', 'index': MATCH, 'row_id': ALL}, 'value'),
     State({'type': 'card-pe-weight', 'index': MATCH, 'row_id': ALL}, 'value'),
     State({'type': 'card-pe-ccy', 'index': MATCH, 'row_id': ALL}, 'value')],
    prevent_initial_call=True
)
def save_portfolio_from_card(n_clicks, name, bench, factor_set_id, tickers, weights, ccys):
    if not n_clicks: return dash.no_update
    if not name: return dbc.Alert("Name required.", color="warning", style={"fontSize": "12px"})
    
    data = []
    for t, w, c in zip(tickers, weights, ccys):
        if t:
            data.append({'ticker': t.upper(), 'weight': float(w) if w else 0, 'currency': c})
            
    if not data: return dbc.Alert("At least one ticker required.", color="warning", style={"fontSize": "12px"})
    
    # We need to extract the ID of the portfolio. It's the 'index' in the trigger.
    ctx = dash.callback_context
    trigger_id = eval(ctx.triggered[0]['prop_id'].split('.')[0])
    p_id = trigger_id['index']
    
    # Save basket
    save_basket(name, data, bench, "USD", factor_set_id=factor_set_id)
    
    return dbc.Alert("Saved!", color="success", style={"fontSize": "12px"}, duration=2000)

# Callbacks for the Create New Portfolio Modal
@callback(
    [Output("modal-create-p", "is_open"),
     Output("new-p-factors", "options")],
    [Input("btn-open-create-modal", "n_clicks"),
     Input("btn-modal-create-p", "n_clicks"),
     Input("btn-modal-cancel-p", "n_clicks")],
    State("modal-create-p", "is_open"),
    prevent_initial_call=True
)
def toggle_create_modal(n_open, n_create, n_cancel, is_open):
    ctx = dash.callback_context
    if not ctx.triggered:
        return is_open, dash.no_update
    
    trigger_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    # Fetch factor models
    from analysis import _get_connection
    import pandas as pd
    conn = _get_connection()
    df_f = pd.read_sql("SELECT id, name FROM factor_sets ORDER BY name", conn)
    f_opts = [{"label": r['name'], "value": r['id']} for r in df_f.to_dict('records')]
    conn.close()
    
    if trigger_id == "btn-open-create-modal" and n_open:
        return True, f_opts
    elif trigger_id in ["btn-modal-create-p", "btn-modal-cancel-p"]:
        return False, dash.no_update
        
    return is_open, dash.no_update

@callback(
    Output("url", "pathname", allow_duplicate=True),
    Input("btn-modal-create-p", "n_clicks"),
    [State("new-p-name", "value"),
     State("new-p-bench", "value"),
     State("new-p-factors", "value"),
     State("new-p-bulk", "value"),
     State("new-p-is-dynamic", "value"),
     State("new-p-issuer", "value"),
     State("new-p-isin", "value")],
    prevent_initial_call=True
)
def create_new_portfolio(n_clicks, name, bench, factor_set_id, bulk_text, is_dynamic, issuer, isin):
    if not n_clicks or not name:
        return dash.no_update
        
    data = []
    if bulk_text:
        import re
        lines = bulk_text.strip().split('\n')
        for line in lines:
            # Try to split by tab, comma, or semicolon first
            parts = re.split(r'[\t,;]', line.strip())
            if len(parts) == 1:
                # If only one part, try to split by space from the right (assuming weight is at the end)
                parts = line.strip().rsplit(None, 1)
                
            if not parts or not parts[0]: continue
            
            ticker = parts[0].strip().upper()
            weight = 0
            if len(parts) > 1:
                try:
                    weight = float(parts[1].replace('%', '').strip())
                except ValueError:
                    pass
            data.append({'ticker': ticker, 'weight': weight, 'currency': 'USD'})
            
    if not data and not is_dynamic:
        return dash.no_update
        
    from analysis import save_basket
    try:
        save_basket(name, data, bench or "SPX Index", "USD", factor_set_id=factor_set_id, is_dynamic=bool(is_dynamic), issuer_name=issuer, isin=isin)
    except Exception as e:
        import traceback
        with open("error.log", "a") as f:
            f.write(f"Error creating portfolio {name}: {e}\n")
            traceback.print_exc(file=f)
        return dash.no_update
        
    return "/"

from dash.dependencies import ALL

@callback(
    [Output("modal-confirm-delete", "is_open"),
     Output("active-delete-id", "data")],
    [Input({'type': 'delete-btn', 'index': ALL}, 'n_clicks'),
     Input("btn-cancel-delete", "n_clicks"),
     Input("btn-confirm-delete", "n_clicks")],
    [State("active-delete-id", "data")],
    prevent_initial_call=True
)
def handle_delete_flow(delete_clicks, cancel_clicks, confirm_clicks, active_id):
    ctx = dash.callback_context
    if not ctx.triggered:
        return False, dash.no_update
        
    trigger_id = ctx.triggered[0]['prop_id']
    
    if 'delete-btn' in trigger_id:
        if not any(delete_clicks):
            return False, dash.no_update
        import json
        prop_dict = json.loads(trigger_id.split('.')[0])
        basket_id = prop_dict['index']
        return True, basket_id
        
    if 'btn-cancel-delete' in trigger_id:
        return False, None
        
    if 'btn-confirm-delete' in trigger_id:
        if active_id:
            from analysis import delete_basket
            delete_basket(active_id)
        return False, None
        
    return False, dash.no_update

@callback(
    [Output("modal-ubs-catchup", "is_open"),
     Output("ubs-catchup-portfolio-info", "children"),
     Output("ubs-catchup-basket-id", "data"),
     Output("ubs-catchup-isin", "data"),
     Output("ubs-catchup-status", "children"),
     Output("ubs-catchup-token", "value")],
    [Input({'type': 'ubs-catchup-btn', 'index': ALL}, 'n_clicks'),
     Input("btn-ubs-catchup-close", "n_clicks")],
    [State("modal-ubs-catchup", "is_open")],
    prevent_initial_call=True
)
def handle_ubs_catchup_modal(btn_clicks, close_clicks, is_open):
    ctx = dash.callback_context
    if not ctx.triggered:
        return dash.no_update
        
    triggered_val = ctx.triggered[0]['value']
    if triggered_val is None or triggered_val == 0:
        return dash.no_update
        
    trigger_id = ctx.triggered[0]['prop_id']
    
    if "btn-ubs-catchup-close" in trigger_id:
        return False, dash.no_update, dash.no_update, dash.no_update, "", dash.no_update
        
    # Find which card was clicked
    import json
    try:
        trigger_dict = json.loads(trigger_id.split('.')[0])
        if trigger_dict.get('type') == 'ubs-catchup-btn':
            # Check if button actually clicked
            # btn_clicks is a list of clicks, find the index of the clicked button
            triggered_idx = ctx.triggered_idx if hasattr(ctx, 'triggered_idx') else None
            # Or just check if the click list has a value for this button
            basket_id = trigger_dict['index']
            
            # Fetch basket details
            from analysis import _get_connection
            import pandas as pd
            conn = _get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT name, isin FROM baskets WHERE id = ?", (basket_id,))
            row = cursor.fetchone()
            conn.close()
            
            if not row:
                return is_open, "Portfolio not found", None, None, "", ""
                
            from scripts.catchup_ubs_weights import get_stored_token
            token = get_stored_token()
            
            info_text = f"Portfolio: {row[0]} | ISIN: {row[1]}"
            return True, info_text, basket_id, row[1], "", token
    except Exception as e:
        print(f"Error opening UBS catch-up modal: {e}")
        
    return is_open, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

@callback(
    Output("ubs-catchup-status", "children", allow_duplicate=True),
    Input("btn-ubs-catchup-run", "n_clicks"),
    [State("ubs-catchup-isin", "data"),
     State("ubs-catchup-token", "value"),
     State("ubs-catchup-start-date", "value")],
    prevent_initial_call=True
)
def execute_ubs_catchup(n_clicks, isin, token, start_date):
    if not n_clicks:
        return dash.no_update
        
    if not isin:
        return dbc.Alert("Error: ISIN not found.", color="danger")
        
    if not token or not token.strip():
        return dbc.Alert("Please provide a valid UBS Neo API Token.", color="warning")
        
    if not start_date:
        return dbc.Alert("Please select a start date.", color="warning")
        
    from scripts.catchup_ubs_weights import run_catchup
    
    try:
        # Run the catch-up process
        result = run_catchup(isin, token.strip(), start_date)
        
        if not result.get("success", False):
            return dbc.Alert(f"Catch-up failed: {result.get('error')}", color="danger")
            
        processed = result.get("processed", 0)
        successes = result.get("success_count", 0)
        failures = result.get("failure_count", 0)
        logs = result.get("detailed_logs", [])
        
        if processed == 0:
            return dbc.Alert("All data is already up-to-date! No missing business days found.", color="success")
            
        summary = f"Processed {processed} business days. Success: {successes}, Failures: {failures}."
        
        # Create detailed report list
        log_items = []
        for l in logs:
            if "Success" in l:
                log_items.append(html.Li(l, className="text-success small"))
            else:
                log_items.append(html.Li(l, className="text-danger small"))
                
        return html.Div([
            dbc.Alert(summary, color="success" if failures == 0 else "warning"),
            html.Div([
                html.Label("Detailed Logs:", className="fw-bold small mb-1"),
                html.Ul(log_items, style={"maxHeight": "150px", "overflowY": "auto", "paddingLeft": "20px"})
            ], className="border p-2 rounded bg-light")
        ])
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return dbc.Alert(f"Exception during catch-up: {str(e)}", color="danger")
