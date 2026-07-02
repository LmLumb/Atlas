"""
layout/navigation.py
--------------------
Header component: Top horizontal navbar for routing.
Sidebar component: Left vertical panel for all backtest controls.
"""

from dash import html, dcc
import dash_bootstrap_components as dbc
from datetime import datetime
from dateutil.relativedelta import relativedelta


def header():
    """Top horizontal bandeau for navigation only."""
    return dbc.Navbar(
        dbc.Container([
            html.A(
                dbc.Row([
                    dbc.Col(html.Div("ATLAS", className="fw-black h3 mb-0", 
                                    style={"color": "var(--primary)", "letterSpacing": "-1px", "fontWeight": "900"})),
                    dbc.Col(html.Div("ANALYTICS ENGINE", className="small text-muted ms-2 mt-2", 
                                    style={"fontSize": "10px", "letterSpacing": "2px", "fontWeight": "600"})),
                ], align="center", className="g-0"),
                href="/",
                style={"textDecoration": "none"},
            ),
            dbc.Nav([
                dbc.NavLink("Portfolio",      href="/",        active="exact"),
                dbc.NavLink("Factors", href="/factors", active="exact"),
                dbc.NavItem(dbc.NavLink("Table Viewer", href="/viewer", className="px-3")),
            ], className="ms-auto", navbar=True),
            
            # Bloomberg Feed toggle remains in header
            dbc.Button(html.I(className="bi bi-terminal"), id="btn-toggle-bbg-feed",
                       color="dark", size="sm", className="ms-4"),
            
        ], fluid=True),
        color="white",
        dark=False,
        className="py-2 border-bottom sticky-top shadow-sm",
        style={"zIndex": "1050"}
    )


def sidebar_controls():
    """
    Core configuration unit for the backtest engine.
    Used within the setup page and the monitoring configuration modal.
    """
    CCY_OPTIONS = [
        {"label": "USD", "value": "USD"}, {"label": "EUR", "value": "EUR"},
        {"label": "CHF", "value": "CHF"}, {"label": "GBP", "value": "GBP"},
        {"label": "JPY", "value": "JPY"},
    ]
    
    return html.Div([
        # Hidden pathname tracker to conditionally hide elements
        dcc.Location(id="sidebar-path-tracker", refresh=False),

        # 1. PRIMARY PORTFOLIO SELECTION (Only visible on home)
        html.Div([
            html.Label("SELECT ACTIVE PORTFOLIO", className="fw-bold small text-primary mb-2 d-block", 
                       style={"fontSize": "11px", "letterSpacing": "1px"}),
            dcc.Dropdown(id='basket-selector', placeholder="Choose a portfolio...", 
                         className="mb-4 shadow-sm"),
        ], id="sidebar-portfolio-selector-div", className="mb-4"),

        # 2. STRATEGY DEFINITION (Read-only in monitoring)
        html.Div([
            html.Label("STRATEGY DEFINITION", className="fw-bold small text-primary mb-2 d-block", style={"fontSize": "11px"}),
            html.Label("BENCHMARK", className="fw-bold small text-muted mb-2 d-block", style={"fontSize": "11px"}),
            dbc.InputGroup([
                dbc.Input(id="benchmark-ticker", placeholder="SPX Index", size="sm", disabled=True),
                dbc.Select(id="benchmark-ccy", options=CCY_OPTIONS, value="USD", size="sm", style={"maxWidth": "75px"}, disabled=True),
            ], size="sm", className="mb-3"),

            html.Label("BASE CURRENCY", className="fw-bold small text-muted mb-2 d-block", style={"fontSize": "11px"}),
            dbc.Select(id="base-currency", options=CCY_OPTIONS, value="USD", size="sm", className="mb-4", disabled=True),
            
            html.Label("RISK FACTORS MODEL", className="fw-bold small text-muted mb-2 d-block", style={"fontSize": "10px"}),
            dcc.Dropdown(id='sidebar-factor-selector', placeholder="Select factors...", className="mb-4 shadow-sm", disabled=True),
            
            html.Label("PORTFOLIO COMPOSITION", className="fw-bold small text-muted mb-2 d-block", style={"fontSize": "10px"}),
            html.Div(id='ticker-badges-container', className="d-flex flex-wrap gap-1 mb-3"),
            dbc.Button([html.I(className="bi bi-plus-lg me-2"), "Add Asset"],
                       id='add-ticker-btn', color="outline-primary", size="sm", className="w-100 mb-4"),
        ], id="sidebar-static-params-div"),

        html.Hr(className="my-4"),

        # 3. BACKTEST CONFIGURATION
        html.Div([
            html.Label("BACKTEST CONFIGURATION", className="fw-bold small text-primary mb-2 d-block", style={"fontSize": "11px"}),
            html.Label("DATES", className="fw-bold small text-muted mb-2 d-block", style={"fontSize": "11px"}),
            dcc.DatePickerRange(
                id='date-picker-range',
                start_date=(datetime.now() - relativedelta(years=1)).strftime('%Y-%m-%d'),
                end_date=datetime.now().strftime('%Y-%m-%d'),
                display_format='YYYY-MM-DD',
                className="mb-2 w-100 x-small-picker"
            ),
            html.Div(id="dynamic-dates-info", className="small text-muted mb-4", style={"fontSize": "11px"}),
        ]),

        # 4. FINAL ACTIONS
        html.Div([
            dbc.Button([html.I(className="bi bi-play-fill me-2"), "Run Monitoring Analytics"], 
                       id="btn-process", color="primary", className="w-100 py-3 mb-4 fw-bold shadow-sm rounded-pill"),
            
            html.Div(id="save-status", className="mt-2"),
            
            # Legacy inputs hidden but kept for callback safety if needed
            html.Div([
                dbc.Input(id="bt-name-input", value="Auto"),
                dbc.Button(id="btn-save-bt"),
            ], style={"display": "none"})
        ], id="sidebar-save-div"),
    ], className="p-2", style={"overflowY": "auto", "backgroundColor": "#fff"})


def bbg_feed_drawer():
    """Offcanvas for the Bloomberg terminal feed console."""
    return dbc.Offcanvas([
        html.Div([
            html.Label("BLOOMBERG TERMINAL FEED", className="fw-bold small text-muted mb-2 d-block"),
            html.Div(
                id="bbg-monitor-logs",
                style={
                    "backgroundColor": "#020617", "color": "#10b981", "padding": "12px",
                    "fontSize": "10px", "fontFamily": "'JetBrains Mono', monospace",
                    "height": "calc(100vh - 100px)", "overflowY": "auto", "borderRadius": "8px",
                    "border": "1px solid #1e293b", "display": "flex", "flexDirection": "column-reverse"
                },
                children=[html.Div("> [SYSTEM] Feed initialized. Ready for query.")]
            )
        ])
    ], id="bbg-feed-offcanvas", title="Bloomberg Feed", is_open=False, placement="end", style={"width": "800px"})
