"""
callbacks/factors.py
--------------------
Handles factor set management:
  • CRUD operations for factor ratios
  • Persistence in SQLite
  • Dynamic row rendering for ratio inputs
  • Global update signal handling for sidebar sync
"""

import dash
from dash import html, dcc, Input, Output, State, ALL, callback, no_update
import dash_bootstrap_components as dbc
from analysis import (
    save_factor_set, get_factor_sets, get_factor_set_details, delete_factor_set
)

# ─── 1. Page-Level Callbacks (Local to /factors) ──────────────────────────────

@callback(
    Output('factor-fields-container', 'children'),
    [Input('factor-set-selector', 'value'),
     Input('add-factor-btn', 'n_clicks')],
    State('factor-fields-container', 'children'),
    prevent_initial_call=False
)
def update_factor_rows(fs_id, n_add, current_children):
    ctx = dash.callback_context
    triggered = ctx.triggered[0]['prop_id'] if ctx.triggered else ""

    # Initial load or selection change
    if not triggered or "factor-set-selector" in triggered:
        if fs_id:
            details = get_factor_set_details(fs_id)
            return [_create_factor_row(f['name'], f['ticker_num'], f['ticker_den']) for f in details]
        return [_create_factor_row()]

    # Add new row
    if "add-factor-btn" in triggered:
        new_row = _create_factor_row()
        return (current_children or []) + [new_row]

    return current_children

@callback(
    [Output('factor-save-status', 'children'),
     Output('factor-update-signal', 'data')],
    [Input('btn-save-factors', 'n_clicks'),
     Input('btn-delete-factors', 'n_clicks')],
    [State('factor-set-name', 'value'),
     State('factor-set-selector', 'value'),
     State({'type': 'f-name', 'index': ALL}, 'value'),
     State({'type': 'f-num', 'index': ALL}, 'value'),
     State({'type': 'f-den', 'index': ALL}, 'value'),
     State('factor-set-default', 'value'),
     State('factor-update-signal', 'data')],
    prevent_initial_call=True
)
def handle_factor_actions(n_save, n_del, set_name, fs_id, names, nums, dens, is_def, signal):
    ctx = dash.callback_context
    btn_id = ctx.triggered[0]['prop_id']

    if "btn-delete-factors" in btn_id:
        if fs_id:
            delete_factor_set(fs_id)
            return dbc.Alert(f"Deleted model ID {fs_id}", color="danger"), signal + 1
        return no_update, no_update

    if "btn-save-factors" in btn_id:
        if not set_name:
            return dbc.Alert("Please provide a model name", color="warning"), no_update
        
        components = []
        for n, num, den in zip(names, nums, dens):
            if n and num and den:
                components.append({'name': n, 'ticker_num': num, 'ticker_den': den})
        
        if not components:
            return dbc.Alert("Add at least one valid factor ratio", color="warning"), no_update
        
        save_factor_set(set_name, components, is_default=is_def)
        return dbc.Alert(f"Model '{set_name}' saved{' (Default)' if is_def else ''}!", color="success"), signal + 1

    return no_update, no_update


@callback(
    [Output('factor-set-selector', 'value'),
     Output('factor-set-name', 'value'),
     Output('factor-set-default', 'value')],
    Input('factor-set-selector', 'value'),
    prevent_initial_call=True
)
def sync_factor_editor(fs_id):
    """Sync the editor fields and the Default checkbox when a model is selected."""
    if not fs_id: return None, "", False
    
    from analysis import get_factor_sets
    sets = get_factor_sets()
    active_set = next((s for s in sets if s['id'] == fs_id), None)
    
    if active_set:
        return fs_id, active_set['name'], bool(active_set['is_default'])
    return fs_id, "", False


@callback(
    Output('factor-list-container', 'children'),
    [Input('factor-update-signal', 'data'),
     Input('url', 'pathname')]
)
def update_factor_list(signal, pathname):
    """Render the visual list of saved factor models with Default badges."""
    if pathname != "/factors":
        return dash.no_update
        
    sets = get_factor_sets()
    if not sets:
        return html.Div("No factor models saved yet.", className="text-muted small")
        
    return [
        dbc.Card(dbc.CardBody(dbc.Row([
            dbc.Col([
                html.Span(s['name'], className="fw-bold me-2 small"),
                dbc.Badge("DEFAULT", color="primary", className="x-small", style={"fontSize": "10px"}) if s['is_default'] else None
            ], width=9),
            dbc.Col(
                dbc.Button(html.I(className="bi bi-pencil-square"), 
                           id={'type': 'load-factor-btn', 'index': s['id']},
                           color="light", size="sm", className="w-100"),
                width=3
            ),
        ])), className="border shadow-sm mb-2")
        for s in sets
    ]

@callback(
    Output('factor-set-selector', 'value', allow_duplicate=True),
    Input({'type': 'load-factor-btn', 'index': ALL}, 'n_clicks'),
    prevent_initial_call=True
)
def load_factor_from_list(n_clicks):
    """Update the selector when a 'Pencil' button is clicked in the list."""
    ctx = dash.callback_context
    if not ctx.triggered or not any(n_clicks):
        return dash.no_update
        
    # Get the ID from the triggered component's ID index
    try:
        prop_id = ctx.triggered[0]['prop_id']
        fs_id = eval(prop_id.split('.')[0])['index']
        return fs_id
    except:
        return dash.no_update


# ─── 2. Global Sync Callbacks (Always active) ───────────────────────────────

@callback(
    [Output('sidebar-factor-selector', 'options'),
     Output('sidebar-factor-selector', 'value', allow_duplicate=True)],
    [Input('factor-update-signal', 'data'),
     Input('url', 'pathname')],
    State('sidebar-factor-selector', 'value'),
    prevent_initial_call='initial_duplicate'
)
def refresh_sidebar_factor_options(signal, pathname, current_val):
    """Keep options in sync and set default model if none selected."""
    sets = get_factor_sets()
    opts = [{"label": s['name'], "value": s['id']} for s in sets]
    
    # If we already have a value (e.g. from URL load), don't override it
    if current_val:
        return opts, dash.no_update
        
    # Otherwise, find the set marked as 'Default'
    default_set = next((s for s in sets if s['is_default']), None)
    return opts, (default_set['id'] if default_set else None)


@callback(
    Output('factor-set-selector', 'options'),
    [Input('factor-update-signal', 'data'),
     Input('url', 'pathname')],
    prevent_initial_call=False
)
def refresh_page_factor_options(signal, pathname):
    if pathname != "/factors":
        return dash.no_update
    
    sets = get_factor_sets()
    return [{"label": s['name'], "value": s['id']} for s in sets]


@callback(
    Output('factor-store', 'data', allow_duplicate=True),
    Input('sidebar-factor-selector', 'value'),
    prevent_initial_call=True
)
def update_store_from_sidebar(fs_id):
    if not fs_id: return []
    return get_factor_set_details(fs_id)


# ─── Helper Functions ────────────────────────────────────────────────────────

def _create_factor_row(name="", num="", den=""):
    idx = str(hash(f"{name}{num}{den}{dash.callback_context.triggered}")) # simple unique index
    return dbc.Row([
        dbc.Col(dbc.Input(placeholder="Factor Name (ex: Growth)", value=name, 
                          id={'type': 'f-name', 'index': idx}, size="sm"), width=3),
        dbc.Col(dbc.Input(placeholder="Numerator Ticker", value=num,
                          id={'type': 'f-num', 'index': idx}, size="sm"), width=4),
        dbc.Col(dbc.Input(placeholder="Denominator Ticker", value=den,
                          id={'type': 'f-den', 'index': idx}, size="sm"), width=4),
        dbc.Col(html.I(className="bi bi-trash text-muted"), width=1, className="align-self-center")
    ], className="mb-2 g-2")
