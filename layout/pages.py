"""
layout/pages.py
---------------
Defines the structure for each page/route in the application.
"""

from dash import html, dcc
import dash_bootstrap_components as dbc

def lobby_page():
    """Lobby page (route: /) showing the portfolio grid."""
    return html.Div([
        # Section 1: Monitoring Grid
        html.Div([
            html.H2("Portfolios", className="fw-bold mb-4"),
            html.Div(id="lobby-portfolio-grid", className="mb-5"),
        ], className="mb-5 mt-4"),
        
        # Modal for Create New Portfolio
        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle("Create New Portfolio")),
            dbc.ModalBody([
                dbc.Row([
                    dbc.Col([
                        html.Label("Strategy Name", className="small fw-bold text-muted mb-1"),
                        dbc.Input(id='new-p-name', placeholder="Ex: Global Equity Alpha", size="sm")
                    ], width=12, className="mb-3"),
                    
                    dbc.Col([
                        html.Label("Benchmark Ticker", className="small fw-bold text-muted mb-1"),
                        dbc.Input(id='new-p-bench', placeholder="SPX Index", size="sm")
                    ], width=12, className="mb-3"),
                    
                    dbc.Col([
                        html.Label("Risk Factors Model", className="small fw-bold text-muted mb-1"),
                        dcc.Dropdown(id='new-p-factors', placeholder="Select Risk Model...")
                    ], width=12, className="mb-3"),
                    
                    dbc.Col([
                        html.Label("Constituents (Ticker, Weight)", className="small fw-bold text-muted mb-1"),
                        dbc.Textarea(id="new-p-bulk", placeholder="AAPL US Equity\t50\nMSFT US Equity\t50", rows=5)
                    ], width=12, className="mb-3"),
                    
                    dbc.Col([
                        dbc.Checkbox(id='new-p-is-dynamic', label="Drifting Weights", value=False)
                    ], width=12, className="mb-3"),
                    
                    dbc.Col([
                        html.Label("Issuer", className="small fw-bold text-muted mb-1"),
                        dcc.Dropdown(id='new-p-issuer', options=[
                            {'label': 'UBS', 'value': 'UBS'},
                            {'label': 'Goldman Sachs', 'value': 'Goldman Sachs'}
                        ], placeholder="Select Issuer...")
                    ], width=6, className="mb-3"),
                    
                    dbc.Col([
                        html.Label("ISIN", className="small fw-bold text-muted mb-1"),
                        dbc.Input(id='new-p-isin', placeholder="Ex: CH1511403995", size="sm")
                    ], width=6, className="mb-3"),
                    
                    dbc.Col([
                        html.Label("Base Value", className="small fw-bold text-muted mb-1"),
                        dbc.Input(id='new-p-base-value', type='number', value=100000, size="sm")
                    ], width=6, className="mb-3"),
                ])
            ]),
            dbc.ModalFooter([
                dbc.Button("Cancel", id="btn-modal-cancel-p", color="secondary", size="sm"),
                dbc.Button("Create", id="btn-modal-create-p", color="success", size="sm")
            ])
        ], id="modal-create-p", size="lg", is_open=False),
        
        # Modal for Delete Confirmation
        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle("Confirm Delete")),
            dbc.ModalBody("Are you sure you want to delete this portfolio?"),
            dbc.ModalFooter([
                dbc.Button("Cancel", id="btn-cancel-delete", color="secondary", size="sm"),
                dbc.Button("Delete", id="btn-confirm-delete", color="danger", size="sm")
            ])
        ], id="modal-confirm-delete", is_open=False),

        # Modal for UBS Catch-up (Rattrapage)
        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle("UBS Weights & Price Catch-up")),
            dbc.ModalBody([
                html.Div(id="ubs-catchup-portfolio-info", className="mb-3 fw-bold text-primary"),
                dcc.Store(id="ubs-catchup-basket-id"),
                dcc.Store(id="ubs-catchup-isin"),
                dbc.Row([
                    dbc.Col([
                        html.Label("UBS Neo API Token (Bearer Token)", className="small fw-bold text-muted mb-1"),
                        dbc.Input(id='ubs-catchup-token', placeholder="Paste your eyJhbGciOi... token here", type="text", size="sm")
                    ], width=12, className="mb-3"),
                    dbc.Col([
                        html.Label("Start Date", className="small fw-bold text-muted mb-1"),
                        dbc.Input(id='ubs-catchup-start-date', type='date', value='2025-12-22', size="sm")
                    ], width=12, className="mb-3"),
                ]),
                dbc.Spinner(html.Div(id="ubs-catchup-status", className="mt-3"))
            ]),
            dbc.ModalFooter([
                dbc.Button("Close", id="btn-ubs-catchup-close", color="secondary", size="sm"),
                dbc.Button("Run Catch-up", id="btn-ubs-catchup-run", color="success", size="sm")
            ])
        ], id="modal-ubs-catchup", size="lg", is_open=False),

    ], className="p-5 page-transition")

def monitoring_page():
    """Main results page for portfolio analysis (route: /monitoring)."""
    return html.Div([
        # Strategic Header with context
        dbc.Row([
            dbc.Col([
                html.Div([
                    html.H2(id="monitoring-portfolio-title", className="fw-bold mb-0 me-3"),
                    dbc.Button([html.I(className="bi bi-arrow-clockwise me-2"), "Refresh"], 
                               id="btn-refresh-page", color="primary", size="sm")
                ], className="d-flex align-items-center mb-1"),
                html.P(id="monitoring-portfolio-subtitle", className="text-muted mb-0 small")
            ], width=8),
            dbc.Col([
                dbc.Button([html.I(className="bi bi-gear-fill me-2"), "Configure Backtest"],
                           id="btn-open-config-modal", color="dark", outline=True, size="sm", className="float-end"),
                dbc.Button([html.I(className="bi bi-arrow-left me-2"), "Back to Lobby"],
                           href="/", color="primary", size="sm", className="float-end me-2")
            ], width=4, className="align-self-center"),
        ], className="mb-4 align-items-center"),

        html.Div(id="monitoring-main-content"),
        
        # Hidden status elements
        html.Div([
            html.Div(id="backtest-config-trigger"),
        ], style={"display": "none"})
    ], className="p-4 page-transition")

def baskets_page():
    """Portfolios management page (route: /baskets)."""
    return html.Div([
        html.Div([
            html.H1("Portfolio Management", className="fw-bold mb-1"),
            html.P("Create, edit and monitor your strategy constituents", className="text-muted mb-4")
        ]),
        
        dbc.Row([
            # Left: Portfolio Editor
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader(html.H5("Portfolio Editor", className="mb-0")),
                    dbc.CardBody([
                        dbc.Row([
                            dbc.Col([
                                html.Label("Active Portfolio", className="small fw-bold text-muted mb-1"),
                                dcc.Dropdown(id='p-editor-selector', placeholder="Select to edit...")
                            ], width=12, className="mb-3"),
                            
                            dbc.Col([
                                html.Label("Strategy Name", className="small fw-bold text-muted mb-1"),
                                dbc.Input(id='p-editor-name', placeholder="Ex: Global Equity Alpha", size="sm")
                            ], width=12, className="mb-3"),
                            
                            dbc.Col([
                                html.Label("Benchmark Ticker", className="small fw-bold text-muted mb-1"),
                                dbc.Input(id='p-editor-bench-ticker', placeholder="SPX Index", size="sm")
                            ], width=8),
                            dbc.Col([
                                html.Label("Bench Ccy", className="small fw-bold text-muted mb-1"),
                                dbc.Select(id='p-editor-bench-ccy', options=[{"label": c, "value": c} for c in ["USD", "EUR", "CHF", "GBP", "JPY", "HKD", "SGD"]], value="USD", size="sm")
                            ], width=4),
                            dbc.Col([
                                html.Label("Associated Risk Model", className="small fw-bold text-muted mb-1"),
                                dcc.Dropdown(id='p-editor-factor-set', placeholder="Select Risk Model...")
                            ], width=12, className="mt-2"),
                        ], className="g-2 mb-4"),
                        
                        html.Hr(className="my-4"),
                        
                        html.Label("CONSTITUENTS & WEIGHTS", className="small fw-bold text-muted mb-2 d-block"),
                        html.Div(id='p-editor-constituents-container', className="d-flex flex-column gap-2 mb-4"),
                        dbc.Stack([
                            dbc.Button([html.I(className="bi bi-plus-circle me-2"), "Add Asset"],
                                       id='p-editor-add-btn', color="info", outline=True, size="sm"),
                            dbc.Button([html.I(className="bi bi-clipboard-plus me-2"), "Bulk Paste"],
                                       id='p-editor-bulk-btn', color="secondary", outline=True, size="sm"),
                        ], direction="horizontal", gap=2),

                        # Bulk Paste Modal
                        dbc.Modal([
                            dbc.ModalHeader(dbc.ModalTitle("Bulk Paste from Excel")),
                            dbc.ModalBody([
                                html.P("Paste columns (Ticker, Weight, Currency) directly from Excel. Currency is optional (default USD).", className="small text-muted"),
                                dbc.Textarea(id="p-editor-bulk-input", placeholder="AAPL US Equity\t50\tUSD\nMSFT US Equity\t50\tUSD", rows=10)
                            ]),
                            dbc.ModalFooter(
                                dbc.Button("Apply", id="p-editor-bulk-apply", color="primary", className="ms-auto")
                            ),
                        ], id="p-editor-bulk-modal", size="lg"),
                        
                        html.Hr(className="my-4"),
                        
                        dbc.Row([
                            dbc.Col(dbc.Button([html.I(className="bi bi-save me-2"), "Save Portfolio"],
                                               id='p-editor-save-btn', color="success", className="w-100"), width=8),
                            dbc.Col(dbc.Button(html.I(className="bi bi-trash"),
                                               id='p-editor-del-btn', color="danger", outline=True, className="w-100"), width=4),
                        ], className="g-2"),
                        html.Div(id='p-editor-status', className="mt-3")
                    ])
                ], className="shadow-sm border-0")
            ], width=7),
            
            # Right: Saved Portfolios List
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader(html.H5("Your Portfolios", className="mb-0")),
                    dbc.CardBody([
                        html.Div(id="basket-list-container", className="d-flex flex-column gap-3")
                    ])
                ], className="shadow-sm border-0 h-100")
            ], width=5),
        ], className="g-4")
    ], className="p-5 page-transition")

def factors_page():
    """Factors configuration page (route: /factors)."""
    return html.Div([
        html.Div([
            html.H1("Regression Factors", className="fw-bold mb-1"),
            html.P("Define and manage your risk factor models", className="text-muted mb-4")
        ]),
        
        dbc.Row([
            # Left: Editor
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader(html.H5("Factor Model Editor", className="mb-0")),
                    dbc.CardBody([
                        dbc.Row([
                            dbc.Col([
                                html.Label("Load Model", className="small fw-bold text-muted mb-1"),
                                dcc.Dropdown(id='factor-set-selector', placeholder="Select to edit...")
                            ], width=12, className="mb-3"),
                            dbc.Col([
                                html.Label("Model Name", className="small fw-bold text-muted mb-1"),
                                dbc.Input(id='factor-set-name', placeholder="Ex: Equity Risk Premium", size="sm")
                            ], width=7),
                            dbc.Col([
                                html.Label("\u00a0", className="d-block mb-1"),
                                dbc.Checkbox(id='factor-set-default', label="Set as Default", value=False, className="small fw-bold mt-1")
                            ], width=5),
                        ], className="g-2 mb-4"),
                        
                        html.Div(id='factor-fields-container', className="d-flex flex-column gap-2 mb-4"),
                        dbc.Button([html.I(className="bi bi-plus-circle me-2"), "Add Factor Row"],
                                   id='add-factor-btn', color="info", outline=True, size="sm"),
                        
                        html.Hr(className="my-4"),
                        
                        dbc.Row([
                            dbc.Col(dbc.Button([html.I(className="bi bi-save me-2"), "Save Model"],
                                               id='btn-save-factors', color="success", className="w-100"), width=8),
                            dbc.Col(dbc.Button(html.I(className="bi bi-trash"),
                                               id='btn-delete-factors', color="danger", outline=True, className="w-100"), width=4),
                        ], className="g-2"),
                        html.Div(id='factor-save-status', className="mt-3")
                    ])
                ], className="shadow-sm border-0")
            ], width=7),
            
            # Right: Saved Models List
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader(html.H5("Saved Factor Models", className="mb-0")),
                    dbc.CardBody([
                        html.Div(id="factor-list-container", className="d-flex flex-column gap-3")
                    ])
                ], className="shadow-sm border-0 h-100")
            ], width=5),
        ], className="g-4")
    ], className="p-5 page-transition")

def viewer_page():
    """Pricing monitor page (route: /viewer)."""
    return html.Div([
        html.Div([
            html.H1("Database Table Viewer", className="fw-bold mb-1"),
            html.P("Explore and audit raw market data and saved backtest tables", className="text-muted mb-4")
        ]),
        
        dbc.Card([
            dbc.CardBody([
                dbc.Row([
                    dbc.Col([
                        html.Label("Select Table", className="small fw-bold text-muted mb-1"),
                        dcc.Dropdown(id="db-table-selector", placeholder="Select table...", style={"position": "relative", "zIndex": "9999"})
                    ], width=8),
                    dbc.Col([
                        html.Label("\u00a0", className="d-block mb-1"),
                        dbc.Button([html.I(className="bi bi-arrow-clockwise me-2"), "Refresh"],
                                   id="btn-refresh-viewer", color="secondary", outline=True, className="w-100")
                    ], width=4),
                ], className="g-3"),
            ], style={"overflow": "visible"})
        ], className="shadow-sm border-0 mb-4", style={"overflow": "visible", "zIndex": "1000"}),
        
        html.Div(id="viewer-grid-container")
    ], className="p-5 page-transition")
