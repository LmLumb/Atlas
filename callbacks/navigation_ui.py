"""
callbacks/navigation_ui.py
--------------------------
Handles UI interactions for the top header: opening/closing Offcanvas drawers.
"""

import dash
from dash import Input, Output, State, callback

@callback(
    Output("portfolio-setup-offcanvas", "is_open"),
    Input("btn-open-portfolio-setup", "n_clicks"),
    State("portfolio-setup-offcanvas", "is_open"),
    prevent_initial_call=True
)
def toggle_portfolio_setup(n, is_open):
    if n:
        return not is_open
    return is_open

@callback(
    Output("bbg-feed-offcanvas", "is_open"),
    Input("btn-toggle-bbg-feed", "n_clicks"),
    State("bbg-feed-offcanvas", "is_open"),
    prevent_initial_call=True
)
def toggle_bbg_feed(n, is_open):
    if n:
        return not is_open
    return is_open


@callback(
    Output("backtest-config-modal", "is_open"),
    [Input("btn-open-config-modal", "n_clicks"),
     Input("btn-process", "n_clicks")],
    State("backtest-config-modal", "is_open"),
    prevent_initial_call=True
)
def toggle_backtest_config(n_open, n_process, is_open):
    """
    Manages the 'is_open' state of the Backtest Configuration modal.
    Ensures it ONLY opens on manual click and closes on manual/auto run IF it was open.
    """
    ctx = dash.callback_context
    if not ctx.triggered:
        return is_open
    
    trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
    
    # 1. Manual Open/Toggle
    if trigger_id == "btn-open-config-modal":
        # We only care about this if it's a real click (n_clicks > 0)
        if n_open:
            return not is_open
        return is_open

    # 2. Closing on Run
    if trigger_id == "btn-process":
        # If the modal is already open, close it when the analysis starts
        if is_open:
            return False
        # If it's already closed, stay closed (no_update prevents unexpected flashes)
        return dash.no_update
        
    return is_open


@callback(
    [Output("benchmark-ticker", "disabled"),
     Output("benchmark-ccy", "disabled"),
     Output("base-currency", "disabled"),
     Output("sidebar-factor-selector", "disabled"),
     Output("sidebar-portfolio-selector-div", "style"),
     Output("add-ticker-btn", "style")],
    [Input("url", "pathname"),
     Input("backtest-config-modal", "is_open")]
)
def lock_sidebar_fields_on_monitoring(pathname, is_modal_open):
    """
    Lock strategy settings when browsing the monitoring page, 
    BUT unlock them if the Configuration Modal is open for a new run.
    """
    is_mon = (pathname == "/monitoring")
    # If we are in monitoring but the modal is OPEN, we UNLOCK for one-off tweaks
    locked = True if (is_mon and not is_modal_open) else False
    
    selector_style = {"display": "none"} if is_mon else {}
    btn_style = {"display": "none"} if is_mon else {}
    
    return locked, locked, locked, locked, selector_style, btn_style

