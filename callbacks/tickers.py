"""
callbacks/tickers.py
--------------------
Manages the dynamic constituent list in the sidebar:

  • update_ticker_store  – add / delete / edit rows in dcc.Store
  • render_ticker_fields – re-render the input group rows from the store
  • load_basket_into_store – populate the store from a saved basket
  • update_basket_options  – keep the basket dropdown in sync
"""

import dash
from dash import html, dcc, Input, Output, State, callback
import dash_bootstrap_components as dbc
from dash import ALL

from analysis import get_baskets, get_basket_details


CCY_OPTIONS = [
    {"label": c, "value": c}
    for c in ["USD", "EUR", "CHF", "GBP", "JPY", "HKD", "SGD"]
]


@callback(
    Output('ticker-store', 'data'),
    [Input('add-ticker-btn',                      'n_clicks'),
     Input({'type': 'delete-ticker', 'index': ALL}, 'n_clicks'),
     Input({'type': 'ticker-field',  'index': ALL}, 'value'),
     Input({'type': 'weight-field',  'index': ALL}, 'value'),
     Input({'type': 'ccy-field',     'index': ALL}, 'value')],
    State('ticker-store', 'data'),
    prevent_initial_call=True,
)
def update_ticker_store(n_add, n_dels, t_values, w_values, ccy_values, store):
    """Add, delete or edit a constituent row in the ticker store."""
    ctx    = dash.callback_context
    if not ctx.triggered:
        return dash.no_update

    trigger = ctx.triggered[0]['prop_id']

    # --- Field edits: sync the entire store from current input values ---
    if any(k in trigger for k in ("ticker-field", "weight-field", "ccy-field")):
        return [
            {'ticker': t, 'weight': w, 'currency': c}
            for t, w, c in zip(t_values, w_values, ccy_values)
        ]

    # --- Add a blank row ---
    if "add-ticker-btn" in trigger:
        return store + [{'ticker': '', 'weight': 0, 'currency': 'USD'}]

    # --- Delete a specific row ---
    if "delete-ticker" in trigger:
        idx   = eval(trigger.split('.')[0])['index']
        new   = [v for i, v in enumerate(store) if i != idx]
        return new if new else [{'ticker': '', 'weight': 0, 'currency': 'USD'}]

    return dash.no_update


@callback(
    Output('ticker-badges-container', 'children'),
    [Input('ticker-store', 'data'),
     Input('url', 'pathname')],
)
def render_ticker_fields(tickers: list, pathname: str):
    """Re-render the constituent input rows whenever the store changes."""
    is_disabled = (pathname == "/monitoring")
    
    return [
        dbc.InputGroup([
            dbc.Input(
                id={'type': 'ticker-field', 'index': i},
                value=item['ticker'], placeholder="Ticker...",
                type="text", style={"flex": "3"},
                disabled=is_disabled
            ),
            dbc.Input(
                id={'type': 'weight-field', 'index': i},
                value=item['weight'], placeholder="%",
                type="number", style={"flex": "1"},
                disabled=is_disabled
            ),
            dbc.Select(
                id={'type': 'ccy-field', 'index': i},
                options=CCY_OPTIONS,
                value=item.get('currency', 'USD'),
                style={"flex": "1.2"},
                disabled=is_disabled
            ),
            # Only show delete button if NOT in monitoring
            dbc.Button(
                html.I(className="bi bi-trash"),
                id={'type': 'delete-ticker', 'index': i},
                color="danger", outline=True,
                style={"display": "none"} if is_disabled else {}
            ),
        ], className="shadow-sm mb-2")
        for i, item in enumerate(tickers)
    ]


@callback(
    [Output('ticker-store', 'data', allow_duplicate=True),
     Output('benchmark-ticker', 'value', allow_duplicate=True),
     Output('benchmark-ccy', 'value', allow_duplicate=True)],
    [Input('basket-selector', 'value'),
     Input('url', 'pathname')],
    prevent_initial_call=True,
)
def load_portfolio_into_engine(portfolio_id, pathname):
    """
    Populate the engine with portfolio constituents and its specific benchmark.
    Triggers on selection OR when returning to the dashboard.
    """
    if pathname not in ["/", "/monitoring"]:
        return dash.no_update, dash.no_update, dash.no_update
        
    if not portfolio_id:
        return dash.no_update, dash.no_update, dash.no_update
    
    details = get_basket_details(portfolio_id)
    return (
        details['constituents'],
        details['benchmark_ticker'],
        details['benchmark_ccy']
    )


@callback(
    Output('basket-selector', 'options'),
    [Input('url', 'pathname'), Input('save-status', 'children')],
)
def refresh_basket_options(*_):
    """Keep the basket dropdown options up to date after saves."""
    return [{"label": b['name'], "value": b['id']} for b in get_baskets()]
