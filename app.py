"""
app.py
------
Application entry point with smart sidebar visibility and focused layout mode.
"""

import dash
from dash import html, dcc, Input, Output, State, callback
import dash_bootstrap_components as dbc

from layout.navigation import header, sidebar_controls, bbg_feed_drawer
from layout.pages      import lobby_page, monitoring_page

# ── Callback registration ──
import callbacks.navigation    # noqa: F401
import callbacks.tickers       # noqa: F401
import callbacks.backtest.core      # noqa: F401
import callbacks.backtest.risk      # noqa: F401
import callbacks.backtest.factors   # noqa: F401
import callbacks.backtest.weights   # noqa: F401
import callbacks.backtest.perf      # noqa: F401
import callbacks.backtest.news      # noqa: F401
import callbacks.attribution   # noqa: F401
import callbacks.correlation   # noqa: F401
import callbacks.history       # noqa: F401
import callbacks.viewer        # noqa: F401
import callbacks.factors       # noqa: F401
import callbacks.navigation_ui # noqa: F401
import callbacks.backtest.drilldown # noqa: F401
import callbacks.performance_toggles # noqa: F401
import callbacks.lobby         # noqa: F401

app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP, dbc.icons.BOOTSTRAP],
    suppress_callback_exceptions=True,
)
app.title = "Atlas"

app.index_string = '''
<!DOCTYPE html>
<html>
    <head>
        {%metas%}
        <title>{%title%}</title>
        <link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><circle cx=%2250%22 cy=%2250%22 r=%2235%22 stroke=%22black%22 stroke-width=%2215%22 fill=%22none%22/></svg>">
        {%css%}
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>
'''

app.layout = dbc.Container([
    dcc.Location(id="url"),
    dcc.Store(id="full-data-store", storage_type='memory'),
    dcc.Store(id="ticker-store", data=[{'ticker': '', 'weight': 0, 'currency': 'USD'}], storage_type='local'),
    dcc.Store(id="active-delete-id", storage_type='memory'),
    dcc.Store(id="active-beta-ticker", storage_type='memory'),
    dcc.Store(id="active-mvar-ticker", storage_type='memory'),
    dcc.Store(id="var-contrib-data-store", storage_type='memory'),
    dcc.Store(id="var-contrib-page-store", data=0, storage_type='memory'),
    dcc.Store(id="factor-store", data=[{'name': 'Growth/Value', 'ticker_num': 'RU10GRTR Index', 'ticker_den': 'RU10VATR Index'}], storage_type='local'),

    header(),
    bbg_feed_drawer(),

    # Main Content Area
    dbc.Row([
        dbc.Col([
            html.Div(id="status-message"),
            html.Div(id="page-content", style={"overflow": "visible"}),
            html.Div(id="stock-list-container"),
            
            # Hidden status elements
            html.Div([
                html.Div(id="factor-save-status"),
                html.Div(id="factor-delete-status"),
                dcc.Store(id='factor-update-signal', data=0, storage_type='local'),
            ], style={"display": "none"}),
        ], id="content-col", width=12, className="p-4 mx-auto", style={"maxWidth": "1800px", "transition": "all 0.3s ease", "overflow": "visible"}),
    ], id="main-layout-row", className="g-0 justify-content-center"),

    # Modals
    dbc.Modal([
        dbc.ModalHeader(dbc.ModalTitle("Backtest Configuration"), close_button=True),
        dbc.ModalBody(sidebar_controls()),
    ], id="backtest-config-modal", size="lg", is_open=False),


    dbc.Modal([
        dbc.ModalHeader(dbc.ModalTitle(id="corr-modal-title")),
        dbc.ModalBody(dcc.Graph(id="corr-evolution-chart")),
    ], id="corr-evolution-modal", size="xl", is_open=False),

    dbc.Modal([
        dbc.ModalHeader(dbc.ModalTitle(id="factor-modal-title")),
        dbc.ModalBody(dcc.Graph(id="factor-detail-scatter")),
    ], id="factor-detail-modal", size="xl", is_open=False),

    dbc.Modal([
        dbc.ModalHeader(dbc.ModalTitle(id="beta-modal-title", className="fw-bold")),
        dbc.ModalBody(id="beta-modal-body"),
    ], id="beta-detail-modal", size="xl", is_open=False),

    dbc.Modal([
        dbc.ModalHeader(dbc.ModalTitle(id="mvar-modal-title", className="fw-bold")),
        dbc.ModalBody(id="mvar-modal-body"),
    ], id="mvar-detail-modal", size="lg", is_open=False),

], fluid=True)

if __name__ == "__main__":
    import os
    debug_mode = True
    if os.environ.get('WERKZEUG_RUN_MAIN') == 'true' or not debug_mode:
        try:
            from analysis import refresh_all_dynamic_portfolios
            refresh_all_dynamic_portfolios()
        except Exception as e:
            print(f"Failed to run daily refresh: {e}")

    app.run(debug=debug_mode, host='192.168.1.33', port=8060)
