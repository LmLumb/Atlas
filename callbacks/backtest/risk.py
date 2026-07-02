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




# (Removed paginate_var_contrib pagination callback as table is now a single AgGrid page)


@callback(
    [Output("left-var-table-container", "children"),
     Output("right-var-contrib-container", "children"),
     Output("var-calculated-metrics-store", "data"),
     Output("var-contrib-data-store", "data")],
    [Input("risk-horizon-selector", "value"),
     Input("risk-window-selector", "value")],
    [State("full-data-store", "data")],
)
def update_risk_metrics(horizon, window_selection, store_data):
    if not store_data:
        return html.Div("No data available.", className="text-muted p-3 text-center"), html.Div("No data available.", className="text-muted p-3 text-center"), None, None
        
    results = store_data.get('results')
    meta = store_data.get('metadata')
    if not results or not meta:
        return html.Div("No data available.", className="text-muted p-3 text-center"), html.Div("No data available.", className="text-muted p-3 text-center"), None, None
        
    try:
        def clean_ticker(t):
            if not t: return ""
            t = str(t).strip().upper()
            for suffix in [" EQUITY", " INDEX", " CURNCY"]:
                if t.endswith(suffix):
                    return t[:-len(suffix)].strip()
            return t

        df = pd.DataFrame(results)
        df['Date'] = pd.to_datetime(df['Date'])
        price_df = df.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
        price_df = price_df.rename(columns=lambda x: clean_ticker(x))
        
        if not price_df.empty:
            all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='B')
            price_df = price_df.reindex(all_days).ffill()
            
        base_ccy = meta.get('base_ccy', 'USD')
        valid_assets = meta.get('valid_assets', [])
        for a in valid_assets:
            a['ticker'] = clean_ticker(a['ticker'])
            
        from analysis import get_fx_mappings
        fx_map = get_fx_mappings()
        
        for asset in valid_assets:
            if asset['currency'] != base_ccy:
                fx = clean_ticker(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
                if asset['ticker'] in price_df.columns and fx in price_df.columns:
                    price_df[asset['ticker']] = price_df[asset['ticker']] * price_df[fx]
                    
        asset_tickers = [a['ticker'] for a in valid_assets]
        weights_map = {a['ticker']: float(a['weight']) for a in valid_assets}
        total_weight = sum(weights_map.values()) or 1
        up_bench = clean_ticker(meta.get('bench_ticker'))
        
        # Always build rebased_df for bench_val lookup
        rebased_df = pd.DataFrame(index=price_df.index)
        for ticker in price_df.columns:
            series = price_df[ticker]
            first_valid = series.first_valid_index()
            if first_valid is not None:
                base_price = series.loc[first_valid]
                rebased_df[ticker] = (series / base_price) * 100 if base_price != 0 else 0
            else:
                rebased_df[ticker] = np.nan

        if meta.get('is_dynamic'):
            from analysis import _get_connection
            conn = _get_connection()
            weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ?", conn, params=(meta.get('basket_id'),))
            conn.close()
            
            if not weights_df.empty:
                weights_df['ticker'] = weights_df['ticker'].apply(clean_ticker)
                weights_df['date'] = pd.to_datetime(weights_df['date'])
                weights_pivot = weights_df.pivot(index='date', columns='ticker', values='weight')
                weights_pivot = weights_pivot.reindex(price_df.index).ffill()
                asset_returns = price_df.pct_change()
                weights_shifted = weights_pivot.shift(1)
                p_returns = (asset_returns * weights_shifted).sum(axis=1)
                valid_mask = weights_shifted.dropna(how='all').index
                p_returns = p_returns[p_returns.index.isin(valid_mask)]
                portfolio_val = (1 + p_returns.fillna(0)).cumprod() * 100
                portfolio_val = portfolio_val.reindex(price_df.index).ffill()
                first_valid_date = p_returns.index.min() if not p_returns.empty else None
                if first_valid_date is not None:
                    portfolio_val.loc[portfolio_val.index < first_valid_date] = 100.0
                else:
                    portfolio_val = portfolio_val.bfill()

                # Use latest dynamic weights for beta calculation (override static weights_map)
                latest_date = weights_df['date'].max()
                latest_w = weights_df[weights_df['date'] == latest_date].set_index('ticker')['weight']
                dyn_total = latest_w.sum() or 1
                weights_map = {t: float(latest_w[t]) for t in latest_w.index if t in asset_tickers}
                total_weight = sum(weights_map.values()) or 1
            else:
                portfolio_val = pd.Series(100.0, index=price_df.index)

            # Dynamic: daily-rebalanced returns via shifted weights
            daily_p_ret = portfolio_val.pct_change()
        else:
            portfolio_val = pd.Series(0.0, index=price_df.index, dtype=float)
            for ticker, weight in weights_map.items():
                if ticker in rebased_df.columns:
                    portfolio_val += rebased_df[ticker].fillna(0) * (weight / total_weight)

            # Static: constant-weight daily-rebalanced returns (matches calculate_risk_metrics)
            asset_returns = price_df[asset_tickers].pct_change().dropna(how='all')
            w_series = pd.Series({t: weights_map[t]/total_weight for t in asset_tickers})
            daily_p_ret = (asset_returns.fillna(0) * w_series).sum(axis=1)

        bench_val = rebased_df[up_bench] if up_bench and up_bench in rebased_df.columns else None
        daily_b_ret = bench_val.pct_change() if bench_val is not None else None
        
        # Slicing the period based on the chosen window selection!
        if window_selection == "3M":
            max_date = daily_p_ret.index.max()
            start_date = max_date - pd.DateOffset(months=3)
            daily_p_ret = daily_p_ret[daily_p_ret.index >= start_date].dropna()
            if daily_b_ret is not None:
                daily_b_ret = daily_b_ret[daily_b_ret.index >= start_date].dropna()
                
            price_sub = price_df[price_df.index >= start_date]
            if not price_sub.empty:
                loc = price_df.index.get_loc(price_sub.index.min())
                if loc > 0:
                    price_df = price_df.iloc[loc - 1:]
                else:
                    price_df = price_sub
            else:
                price_df = price_sub
        elif window_selection == "1M":
            max_date = daily_p_ret.index.max()
            start_date = max_date - pd.DateOffset(months=1)
            daily_p_ret = daily_p_ret[daily_p_ret.index >= start_date].dropna()
            if daily_b_ret is not None:
                daily_b_ret = daily_b_ret[daily_b_ret.index >= start_date].dropna()
                
            price_sub = price_df[price_df.index >= start_date]
            if not price_sub.empty:
                loc = price_df.index.get_loc(price_sub.index.min())
                if loc > 0:
                    price_df = price_df.iloc[loc - 1:]
                else:
                    price_df = price_sub
            else:
                price_df = price_sub
        else:
            daily_p_ret = daily_p_ret.dropna()
            if daily_b_ret is not None:
                daily_b_ret = daily_b_ret.dropna()
            
        # Calculate VaR & risk metrics using the modularized engine on the sliced data
        pp95, metrics_store, hp95, hp99 = calculate_risk_metrics(
            daily_p_ret, 
            daily_b_ret, 
            asset_tickers, 
            weights_map, 
            price_df, 
            total_weight, 
            up_bench
        )
        
        is_monthly = (horizon == "MONTHLY")
        metrics = metrics_store["monthly_var_metrics"] if is_monthly else metrics_store["daily_var_metrics"]
        contrib_data = metrics_store["monthly_contrib_data"] if is_monthly else metrics_store["daily_contrib_data"]
        title_prefix = "Monthly" if is_monthly else "Daily"
        
        # Unpack metrics
        (
            hp95, hp99, pp95, pp99, 
            hb95, hb99, pb95, pb99, 
            rh95, rh99, rp95, rp99, 
            hc95, hc99, hcb95, hcb99, 
            hcr95, hcr99, bench_name
        ) = metrics

        bench_name = bench_name or "Benchmark"

        # Calculate 90% metrics dynamically
        hp90 = -np.percentile(daily_p_ret, 10) * 100
        mean_p = daily_p_ret.mean()
        std_p = daily_p_ret.std()
        pp90 = -(mean_p - 1.28155 * std_p) * 100
        hc90 = -daily_p_ret[daily_p_ret <= -hp90/100].mean() * 100 if len(daily_p_ret[daily_p_ret <= -hp90/100]) > 0 else hp90

        hb90, pb90, hcb90 = None, None, None
        rh90, rp90, hcr90 = None, None, None
        if daily_b_ret is not None and not daily_b_ret.empty:
            hb90 = -np.percentile(daily_b_ret, 10) * 100
            mean_b = daily_b_ret.mean()
            std_b = daily_b_ret.std()
            pb90 = -(mean_b - 1.28155 * std_b) * 100
            hcb90 = -daily_b_ret[daily_b_ret <= -hb90/100].mean() * 100 if len(daily_b_ret[daily_b_ret <= -hb90/100]) > 0 else hb90
            
            aligned = pd.concat([daily_p_ret, daily_b_ret], axis=1).dropna()
            if len(aligned) > 1:
                active_ret = aligned.iloc[:, 0] - aligned.iloc[:, 1]
                rh90 = -np.percentile(active_ret, 10) * 100
                mean_act = active_ret.mean()
                std_act = active_ret.std()
                rp90 = -(mean_act - 1.28155 * std_act) * 100
                hcr90 = -active_ret[active_ret <= -rh90/100].mean() * 100 if len(active_ret[active_ret <= -rh90/100]) > 0 else rh90

        # Scale 90% metrics if monthly
        if is_monthly:
            scaling_factor = np.sqrt(21)
            hp90 *= scaling_factor
            pp90 *= scaling_factor
            hc90 *= scaling_factor
            if hb90 is not None:
                hb90 *= scaling_factor
                pb90 *= scaling_factor
                hcb90 *= scaling_factor
            if rh90 is not None:
                rh90 *= scaling_factor
                rp90 *= scaling_factor
                hcr90 *= scaling_factor

        # Helpers for nominal calculation and bps differences
        def get_nominal(val):
            if val is None:
                return None
            try:
                if np.isnan(val):
                    return None
            except Exception:
                pass
            return (val / 100) * 1000000

        def get_diff_bps(p_val, b_val):
            if p_val is None or b_val is None:
                return None
            try:
                if np.isnan(p_val) or np.isnan(b_val):
                    return None
            except Exception:
                pass
            return (p_val - b_val) * 100

        # Helper to construct row objects
        def make_level_data(hp, pp, hc, hb, pb, hcb, rh, rp, hcr):
            return [
                {
                    "method": "Historical VaR",
                    "portfolio": round(hp, 3) if hp is not None else None,
                    "nominal": round(get_nominal(hp), 0) if hp is not None else None,
                    "bench": round(hb, 3) if hb is not None else None,
                    "diff": round(get_diff_bps(hp, hb), 0) if hp is not None else None,
                    "relative": round(rh, 3) if rh is not None else None
                },
                {
                    "method": "Parametric VaR",
                    "portfolio": round(pp, 3) if pp is not None else None,
                    "nominal": round(get_nominal(pp), 0) if pp is not None else None,
                    "bench": round(pb, 3) if pb is not None else None,
                    "diff": round(get_diff_bps(pp, pb), 0) if pp is not None else None,
                    "relative": round(rp, 3) if rp is not None else None
                },
                {
                    "method": "Expected Shortfall (CVaR)",
                    "portfolio": round(hc, 3) if hc is not None else None,
                    "nominal": round(get_nominal(hc), 0) if hc is not None else None,
                    "bench": round(hcb, 3) if hcb is not None else None,
                    "diff": round(get_diff_bps(hc, hcb), 0) if hc is not None else None,
                    "relative": round(hcr, 3) if hcr is not None else None
                }
            ]

        # Construct three datasets
        data_99 = make_level_data(hp99, pp99, hc99, hb99, pb99, hcb99, rh99, rp99, hcr99)
        data_95 = make_level_data(hp95, pp95, hc95, hb95, pb95, hcb95, rh95, rp95, hcr95)
        data_90 = make_level_data(hp90, pp90, hc90, hb90, pb90, hcb90, rh90, rp90, hcr90)

        # Define columns for left AgGrid
        left_columnDefs = [
            {
                "field": "method", 
                "headerName": "Calculation Method", 
                "sortable": True, 
                "resizable": True, 
                "flex": 1.4, 
                "minWidth": 160,
                "cellStyle": {"fontWeight": "bold", "color": "#1e293b"}
            },
            {
                "field": "portfolio", 
                "headerName": "Portfolio VaR (%)", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned",
                "flex": 1,
                "minWidth": 100,
                "valueFormatter": {"function": "params.value !== null ? params.value.toFixed(3) + '%' : '-'"}
            },
            {
                "field": "nominal", 
                "headerName": "Nominal VaR ($1M)", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned",
                "flex": 1.1,
                "minWidth": 110,
                "cellStyle": {"fontWeight": "bold", "color": "#0f172a"},
                "valueFormatter": {"function": "params.value !== null ? d3.format(',.0f')(params.value) : '-'"}
            },
            {
                "field": "bench", 
                "headerName": f"{bench_name} VaR (%)", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned",
                "flex": 1,
                "minWidth": 100,
                "valueFormatter": {"function": "params.value !== null ? params.value.toFixed(3) + '%' : '-'"}
            },
            {
                "field": "diff", 
                "headerName": "Diff (bps)", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned",
                "flex": 1,
                "minWidth": 90,
                "cellStyle": {
                    "styleConditions": [
                        {
                            "condition": "params.value > 0",
                            "style": {"color": "#dc2626", "fontWeight": "bold"}
                        },
                        {
                            "condition": "params.value < 0",
                            "style": {"color": "#16a34a", "fontWeight": "bold"}
                        }
                    ]
                },
                "valueFormatter": {"function": "params.value !== null ? (params.value >= 0 ? '+' : '') + params.value.toFixed(0) + ' bps' : '-'"}
            },
            {
                "field": "relative", 
                "headerName": "Relative VaR (%)", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned",
                "flex": 1,
                "minWidth": 100,
                "cellStyle": {"color": "#0d6efd", "fontWeight": "600"},
                "valueFormatter": {"function": "params.value !== null ? params.value.toFixed(3) + '%' : '-'"}
            }
        ]

        # Render Left Table as beautiful stacked AgGrids
        left_table = html.Div([
            html.H5("Portfolio Value-at-Risk (VaR) & CVaR Summary", className="fw-bold text-muted mb-4 small"),
            
            # 99% Section
            html.Div([
                html.Div([
                    html.Span("99% Confidence Level", className="fw-bold text-white small px-2 py-1 rounded bg-danger shadow-sm", style={"fontSize": "11px"})
                ], className="mb-2"),
                dag.AgGrid(
                    id="var-method-aggrid-99",
                    rowData=data_99,
                    columnDefs=left_columnDefs,
                    defaultColDef={"sortable": True, "resizable": True},
                    className="ag-theme-alpine ag-grid-transparent",
                    style={"height": "140px", "width": "100%"},
                    dashGridOptions={"rowHeight": 30, "headerHeight": 32}
                )
            ], className="mb-4"),
            
            # 95% Section
            html.Div([
                html.Div([
                    html.Span("95% Confidence Level", className="fw-bold text-dark small px-2 py-1 rounded bg-warning shadow-sm", style={"fontSize": "11px", "fontWeight": "700"})
                ], className="mb-2"),
                dag.AgGrid(
                    id="var-method-aggrid-95",
                    rowData=data_95,
                    columnDefs=left_columnDefs,
                    defaultColDef={"sortable": True, "resizable": True},
                    className="ag-theme-alpine ag-grid-transparent",
                    style={"height": "140px", "width": "100%"},
                    dashGridOptions={"rowHeight": 30, "headerHeight": 32}
                )
            ], className="mb-4"),
            
            # 90% Section
            html.Div([
                html.Div([
                    html.Span("90% Confidence Level", className="fw-bold text-white small px-2 py-1 rounded bg-success shadow-sm", style={"fontSize": "11px"})
                ], className="mb-2"),
                dag.AgGrid(
                    id="var-method-aggrid-90",
                    rowData=data_90,
                    columnDefs=left_columnDefs,
                    defaultColDef={"sortable": True, "resizable": True},
                    className="ag-theme-alpine ag-grid-transparent",
                    style={"height": "140px", "width": "100%"},
                    dashGridOptions={"rowHeight": 30, "headerHeight": 32}
                )
            ], className="mb-2")
        ])
        
        # Prepare data for AgGrid
        grid_data = []
        for item in contrib_data:
            grid_data.append({
                "ticker": item["ticker"],
                "weight": round(item["weight"] * 100, 2),
                "beta": round(item["beta"], 3),
                "mvar": round(item["mvar"], 3),
                "comp_var": round(item["comp_var"], 3),
                "contrib_pct": round(item["contrib_pct"], 2)
            })

        columnDefs = [
            {"field": "ticker", "headerName": "Asset Ticker", "sortable": True, "resizable": True, "flex": 1, "minWidth": 90},
            {"field": "weight", "headerName": "Weight (%)", "sortable": True, "resizable": True, "type": "rightAligned", "flex": 1, "minWidth": 80},
            {
                "field": "beta", 
                "headerName": "Beta vs Ptf", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned",
                "flex": 1,
                "minWidth": 90,
                "cellStyle": {"cursor": "pointer", "textDecoration": "underline", "color": "#0d6efd", "fontWeight": "600"}
            },
            {
                "field": "mvar", 
                "headerName": "Marginal VaR (%)", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned",
                "flex": 1.2,
                "minWidth": 110,
                "cellStyle": {"cursor": "pointer", "textDecoration": "underline", "color": "#0d6efd", "fontWeight": "600"}
            },
            {
                "field": "comp_var", 
                "headerName": "Component VaR (%)", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned", 
                "flex": 1.2, 
                "minWidth": 110,
                "cellStyle": {
                    "styleConditions": [
                        {
                            "condition": "params.value < 0",
                            "style": {"backgroundColor": "#e0f2fe", "color": "#0369a1", "fontWeight": "bold"}
                        },
                        {
                            "condition": "params.value >= 0 && params.value <= 0.05",
                            "style": {"backgroundColor": "#dcfce7", "color": "#15803d"}
                        },
                        {
                            "condition": "params.value > 0.05 && params.value <= 0.15",
                            "style": {"backgroundColor": "#fef9c3", "color": "#854d0e"}
                        },
                        {
                            "condition": "params.value > 0.15 && params.value <= 0.30",
                            "style": {"backgroundColor": "#ffedd5", "color": "#c2410c", "fontWeight": "600"}
                        },
                        {
                            "condition": "params.value > 0.30",
                            "style": {"backgroundColor": "#fee2e2", "color": "#b91c1c", "fontWeight": "bold"}
                        }
                    ]
                }
            },
            {
                "field": "contrib_pct", 
                "headerName": "Contrib. (%)", 
                "sortable": True, 
                "resizable": True, 
                "type": "rightAligned", 
                "flex": 1, 
                "minWidth": 90,
                "cellStyle": {
                    "styleConditions": [
                        {
                            "condition": "params.value < 0",
                            "style": {"backgroundColor": "#e0f2fe", "color": "#0369a1", "fontWeight": "bold"}
                        },
                        {
                            "condition": "params.value >= 0 && params.value <= 5",
                            "style": {"backgroundColor": "#dcfce7", "color": "#15803d"}
                        },
                        {
                            "condition": "params.value > 5 && params.value <= 10",
                            "style": {"backgroundColor": "#fef9c3", "color": "#854d0e"}
                        },
                        {
                            "condition": "params.value > 10 && params.value <= 20",
                            "style": {"backgroundColor": "#ffedd5", "color": "#c2410c", "fontWeight": "600"}
                        },
                        {
                            "condition": "params.value > 20",
                            "style": {"backgroundColor": "#fee2e2", "color": "#b91c1c", "fontWeight": "bold"}
                        }
                    ]
                }
            }
        ]

        right_layout = html.Div([
            dag.AgGrid(
                id="var-contrib-aggrid",
                rowData=grid_data,
                columnDefs=columnDefs,
                defaultColDef={"sortable": True, "resizable": True},
                className="ag-theme-alpine ag-grid-transparent",
                style={"height": "600px", "width": "100%"}
            )
        ])
        
        return left_table, right_layout, metrics_store, contrib_data
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return html.Div(f"Error calculating risk metrics: {e}"), html.Div(f"Error: {e}"), None, None


@callback(
    [Output("active-beta-ticker", "data"),
     Output("beta-detail-modal", "is_open")],
    [Input("var-contrib-aggrid", "cellClicked")],
    [State("var-contrib-aggrid", "virtualRowData")],
    prevent_initial_call=True
)
def open_beta_modal(cell_clicked, virtual_row_data):
    if not cell_clicked or cell_clicked.get("colId") != "beta":
        return no_update, no_update
        
    row_index = cell_clicked.get("rowIndex")
    if row_index is None or not virtual_row_data:
        return no_update, no_update
        
    try:
        row = virtual_row_data[row_index]
        ticker = row.get("ticker")
        if ticker:
            return ticker, True
    except Exception:
        pass
        
    return no_update, no_update


@callback(
    [Output("beta-modal-title", "children"),
     Output("beta-modal-body", "children")],
    [Input("active-beta-ticker", "data"),
     Input("risk-window-selector", "value")],
    [State("full-data-store", "data"),
     State("risk-horizon-selector", "value")],
    prevent_initial_call=True
)
def update_beta_modal_content(clicked_ticker, window_selection, store_data, horizon):
    if not clicked_ticker or not store_data:
        return "", ""
        
    results = store_data.get('results')
    meta = store_data.get('metadata')
    if not results or not meta:
        return "", ""
        
    try:
        def clean_ticker(t):
            if not t: return ""
            t = str(t).strip().upper()
            for suffix in [" EQUITY", " INDEX", " CURNCY"]:
                if t.endswith(suffix):
                    return t[:-len(suffix)].strip()
            return t

        df = pd.DataFrame(results)
        df['Date'] = pd.to_datetime(df['Date'])
        price_df = df.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
        price_df = price_df.rename(columns=lambda x: clean_ticker(x))
        
        if not price_df.empty:
            all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='B')
            price_df = price_df.reindex(all_days).ffill()
            
        base_ccy = meta.get('base_ccy', 'USD')
        valid_assets = meta.get('valid_assets', [])
        for a in valid_assets:
            a['ticker'] = clean_ticker(a['ticker'])
            
        from analysis import get_fx_mappings
        fx_map = get_fx_mappings()
        
        for asset in valid_assets:
            if asset['currency'] != base_ccy:
                fx = clean_ticker(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
                if asset['ticker'] in price_df.columns and fx in price_df.columns:
                    price_df[asset['ticker']] = price_df[asset['ticker']] * price_df[fx]
                    
        asset_tickers = [a['ticker'] for a in valid_assets]
        weights_map = {a['ticker']: float(a['weight']) for a in valid_assets}
        total_weight = sum(weights_map.values()) or 1
        
        if meta.get('is_dynamic'):
            from analysis import _get_connection
            conn = _get_connection()
            weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ?", conn, params=(meta.get('basket_id'),))
            conn.close()
            
            if not weights_df.empty:
                weights_df['ticker'] = weights_df['ticker'].apply(clean_ticker)
                weights_df['date'] = pd.to_datetime(weights_df['date'])
                latest_date = weights_df['date'].max()
                latest_w = weights_df[weights_df['date'] == latest_date].set_index('ticker')['weight']
                weights_map = {t: float(latest_w[t]) for t in latest_w.index if t in asset_tickers}
                total_weight = sum(weights_map.values()) or 1

        # Use exactly the same static portfolio return simulation as calculate_risk_metrics
        # Compute asset returns on full price_df first to get the last TRADING day
        # (matches daily_p_ret.index.max() used in update_risk_metrics)
        asset_returns_full = price_df[asset_tickers].pct_change().dropna(how='all')
        max_date = asset_returns_full.index.max()

        if window_selection == "3M":
            start_date = max_date - pd.DateOffset(months=3)
            window_label = "Last 3 Months"
        elif window_selection == "1M":
            start_date = max_date - pd.DateOffset(months=1)
            window_label = "Last 1 Month"
        else:
            start_date = None
            window_label = "Entire Period"

        if start_date is not None:
            # Apply same 1-day buffer slicing as calculate_risk_metrics
            price_df_modal = price_df.copy()
            price_sub = price_df_modal[price_df_modal.index >= start_date]
            if not price_sub.empty:
                loc = price_df_modal.index.get_loc(price_sub.index.min())
                price_df_modal = price_df_modal.iloc[loc - 1:] if loc > 0 else price_sub
        else:
            price_df_modal = price_df.copy()

        asset_returns = price_df_modal[asset_tickers].pct_change().dropna(how='all')
        w_series = pd.Series({t: weights_map.get(t, 0.0)/total_weight for t in asset_tickers})
        daily_p_ret = (asset_returns.fillna(0) * w_series).sum(axis=1)
        asset_pct = asset_returns[clicked_ticker] if clicked_ticker in asset_returns.columns else pd.Series(dtype=float)
        aligned = pd.concat([asset_pct, daily_p_ret], axis=1)
        aligned.columns = ['Asset', 'Portfolio']

        aligned = aligned.dropna()
        if aligned.empty or len(aligned) < 2:
            return f"Beta Details: {clicked_ticker}", html.Div("Insufficient historical data for the selected period.")
            
        # Calculation parameters
        cov_daily = aligned['Asset'].cov(aligned['Portfolio'])
        var_daily_p = aligned['Portfolio'].var()
        
        std_daily_a = aligned['Asset'].std()
        std_daily_p = aligned['Portfolio'].std()
        
        corr = aligned['Asset'].corr(aligned['Portfolio'])
        
        # Scaling factor depending on daily/monthly horizon
        is_monthly = (horizon == "MONTHLY")
        scaling_factor = np.sqrt(21) if is_monthly else 1.0
        
        # Calculate daily beta and other stats
        beta = cov_daily / var_daily_p if var_daily_p > 0 else 0
        
        std_ann_a = std_daily_a * np.sqrt(252) * 100
        std_ann_p = std_daily_p * np.sqrt(252) * 100
        
        # Build scatter plot
        x_val = aligned['Portfolio'] * 100
        y_val = aligned['Asset'] * 100
        slope, intercept = np.polyfit(x_val, y_val, 1)
        
        # Format the date index as string for the hover text
        dates_str = aligned.index.strftime('%Y-%m-%d').tolist()
        
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=x_val,
            y=y_val,
            mode='markers',
            name='Daily Returns',
            text=dates_str,
            marker=dict(color='rgba(99, 102, 241, 0.4)', size=6, line=dict(color='white', width=0.5)),
            hovertemplate="<b>Date: %{text}</b><br>Portfolio: %{x:+.2f}%<br>Asset: %{y:+.2f}%<extra></extra>"
        ))
        
        x_line = np.linspace(x_val.min(), x_val.max(), 100)
        y_line = slope * x_line + intercept
        fig.add_trace(go.Scatter(
            x=x_line,
            y=y_line,
            mode='lines',
            name=f'Regression Line (Slope/Beta = {slope:.3f})',
            line=dict(color='#ef4444', width=2.5),
            hovertemplate="Portfolio: %{x:+.2f}%<br>Fitted Asset: %{y:+.2f}%<extra></extra>"
        ))
        
        fig.update_layout(
            xaxis_title="Portfolio Daily Return (%)",
            yaxis_title=f"{clicked_ticker} Daily Return (%)",
            template="plotly_white",
            font_family="Inter",
            height=350,
            margin=dict(t=10, b=20, l=20, r=20),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )
        
        # Details layout
        details = dbc.Row([
            dbc.Col([
                html.Div([
                    html.H6("BETA DECOMPOSITION FORMULA", className="text-muted small fw-bold mb-3", style={"letterSpacing": "1px"}),
                    
                    html.Div([
                        html.Span("β", style={"fontSize": "24px", "fontWeight": "800", "color": "#6366f1"}),
                        html.Sub("asset", style={"fontSize": "12px", "fontWeight": "700", "color": "#6366f1", "marginRight": "8px"}),
                        html.Span("= ", style={"fontSize": "20px", "fontWeight": "600"}),
                        html.Div([
                            html.Span("Cov(R", style={"fontSize": "16px", "fontWeight": "600"}),
                            html.Sub("asset", style={"fontSize": "10px"}),
                            html.Span(", R", style={"fontSize": "16px", "fontWeight": "600"}),
                            html.Sub("portfolio", style={"fontSize": "10px"}),
                            html.Span(")", style={"fontSize": "16px", "fontWeight": "600"}),
                            html.Hr(style={"margin": "2px 0", "borderTop": "2px solid #334155"}),
                            html.Span("Var(R", style={"fontSize": "16px", "fontWeight": "600"}),
                            html.Sub("portfolio", style={"fontSize": "10px"}),
                            html.Span(")", style={"fontSize": "16px", "fontWeight": "600"}),
                        ], style={"display": "inline-block", "verticalAlign": "middle", "textAlign": "center", "marginRight": "12px"}),
                        html.Span("=  ρ  × ", style={"fontSize": "20px", "fontWeight": "600"}),
                        html.Div([
                            html.Span("σ", style={"fontSize": "16px", "fontWeight": "600"}),
                            html.Sub("asset", style={"fontSize": "10px"}),
                            html.Hr(style={"margin": "2px 0", "borderTop": "2px solid #334155"}),
                            html.Span("σ", style={"fontSize": "16px", "fontWeight": "600"}),
                            html.Sub("portfolio", style={"fontSize": "10px"}),
                        ], style={"display": "inline-block", "verticalAlign": "middle", "textAlign": "center"}),
                    ], className="p-3 bg-light rounded text-center border mb-4 shadow-sm font-family-Inter d-flex align-items-center justify-content-center"),
                    
                    html.Table([
                        html.Tbody([
                            html.Tr([
                                html.Td("Asset Volatility (Daily / Ann.)", className="py-2 fw-semibold text-dark text-start"),
                                html.Td(f"{std_daily_a:.4f} / {std_ann_a:.2f}%", className="py-2 text-end text-muted")
                            ]),
                            html.Tr([
                                html.Td("Portfolio Volatility (Daily / Ann.)", className="py-2 fw-semibold text-dark text-start"),
                                html.Td(f"{std_daily_p:.4f} / {std_ann_p:.2f}%", className="py-2 text-end text-muted")
                            ]),
                            html.Tr([
                                html.Td("Correlation (ρ) between Ticker & Portfolio", className="py-2 fw-bold text-primary text-start"),
                                html.Td(f"{corr:.4f}", className="py-2 text-end text-primary fw-bold")
                            ]),
                            html.Tr([
                                html.Td("Daily Covariance", className="py-2 fw-semibold text-dark text-start"),
                                html.Td(f"{cov_daily:.6f}", className="py-2 text-end text-muted")
                            ]),
                            html.Tr([
                                html.Td("Daily Portfolio Variance", className="py-2 fw-semibold text-dark text-start"),
                                html.Td(f"{var_daily_p:.6f}", className="py-2 text-end text-muted")
                            ]),
                            html.Tr([
                                html.Td("Beta Coefficient (β)", className="py-2 fw-extrabold text-danger text-start", style={"fontSize": "1.1rem"}),
                                html.Td(f"{beta:.4f}", className="py-2 text-end text-danger fw-extrabold", style={"fontSize": "1.1rem"})
                            ]),
                            html.Tr([
                                html.Td("Data Points (Trading Days)", className="py-2 fw-semibold text-dark text-start"),
                                html.Td(f"{len(aligned)}", className="py-2 text-end text-muted")
                            ])
                        ])
                    ], className="w-100 font-family-Inter text-muted mb-4", style={"fontSize": "13px"}),
                    
                    html.Div([
                        html.H6("STEP-BY-STEP CALCULATION", className="small fw-bold mb-2 text-dark", style={"letterSpacing": "0.5px"}),
                        html.P([
                            html.Strong("Approach 1 (Covariance / Variance):"), html.Br(),
                            html.Code(f"β = {cov_daily:.6f} / {var_daily_p:.6f} = {beta:.4f}", className="d-block p-2 bg-light border rounded text-dark my-1"),
                        ], className="small mb-3"),
                        html.P([
                            html.Strong("Approach 2 (Correlation × Volatility Ratio):"), html.Br(),
                            html.Code(f"β = {corr:.4f} × ({std_daily_a:.6f} / {std_daily_p:.6f}) = {corr:.4f} × {std_daily_a/std_daily_p:.4f} = {beta:.4f}", className="d-block p-2 bg-light border rounded text-dark my-1"),
                        ], className="small mb-0")
                    ], className="bg-light-subtle border p-3 rounded shadow-sm mb-3"),
                    
                ], className="p-3")
            ], width=5),
            dbc.Col([
                html.Div([
                    html.H6(f"RETURNS SCATTER PLOT & REGRESSION ({window_label})", className="text-muted small fw-bold mb-3", style={"letterSpacing": "1px"}),
                    dcc.Graph(figure=fig),
                    html.P([
                        html.I(className="bi bi-info-circle me-2 text-primary"),
                        f"Each dot represents a single day's joint return of {clicked_ticker} (y-axis) vs the Portfolio (x-axis). The slope of the red line is exactly the Beta ({beta:.4f})."
                    ], className="small text-muted mt-3 mb-3"),
                    
                    dbc.Button(
                        "Show Raw Data Series",
                        id="collapse-raw-data-btn",
                        className="w-100 fw-bold",
                        color="secondary",
                        outline=True,
                        size="sm",
                        n_clicks=0,
                    ),
                    dbc.Collapse(
                        html.Div(
                            dash_table.DataTable(
                                columns=[
                                    {"name": "Date", "id": "Date"},
                                    {"name": f"{clicked_ticker} Return", "id": "Asset"},
                                    {"name": "Portfolio Return", "id": "Portfolio"}
                                ],
                                data=aligned.reset_index().rename(columns={"index": "Date"}).assign(
                                    Date=lambda df: df['Date'].dt.strftime('%Y-%m-%d'),
                                    Asset=lambda df: (df['Asset'] * 100).round(4).astype(str) + '%',
                                    Portfolio=lambda df: (df['Portfolio'] * 100).round(4).astype(str) + '%'
                                ).to_dict("records"),
                                style_table={'height': '250px', 'overflowY': 'auto'},
                                style_cell={'textAlign': 'center', 'fontFamily': 'Inter', 'fontSize': '12px'},
                                style_header={'fontWeight': 'bold', 'backgroundColor': '#f8f9fa'},
                                style_data_conditional=[
                                    {
                                        'if': {'row_index': 'odd'},
                                        'backgroundColor': '#f9fafb'
                                    }
                                ]
                            ),
                            className="mt-2 border rounded"
                        ),
                        id="collapse-raw-data",
                        is_open=False,
                    )
                ], className="p-3 bg-white border rounded shadow-sm")
            ], width=7)
        ], className="g-4")
        
        title = f"Beta Calculation Details: {clicked_ticker} vs Portfolio ({window_label})"
        return title, details
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return "Error", html.Div(f"An error occurred: {e}")

@callback(
    Output("collapse-raw-data", "is_open"),
    [Input("collapse-raw-data-btn", "n_clicks")],
    [State("collapse-raw-data", "is_open")],
    prevent_initial_call=True
)
def toggle_raw_data_collapse(n, is_open):
    if n:
        return not is_open
    return is_open

@callback(
    [Output("active-mvar-ticker", "data"),
     Output("mvar-detail-modal", "is_open")],
    [Input("var-contrib-aggrid", "cellClicked")],
    [State("var-contrib-aggrid", "virtualRowData")],
    prevent_initial_call=True
)
def open_mvar_modal(cell_clicked, virtual_row_data):
    if not cell_clicked or cell_clicked.get("colId") != "mvar":
        return no_update, no_update
        
    row_index = cell_clicked.get("rowIndex")
    if row_index is None or not virtual_row_data:
        return no_update, no_update
        
    try:
        row = virtual_row_data[row_index]
        ticker = row.get("ticker")
        if ticker:
            return ticker, True
    except Exception:
        pass
        
    return no_update, no_update

@callback(
    [Output("mvar-modal-title", "children"),
     Output("mvar-modal-body", "children")],
    [Input("active-mvar-ticker", "data"),
     Input("risk-window-selector", "value")],
    [State("var-contrib-data-store", "data"),
     State("risk-horizon-selector", "value")],
    prevent_initial_call=True
)
def update_mvar_modal_content(clicked_ticker, window_selection, contrib_data, horizon):
    if not clicked_ticker or not contrib_data:
        return "", ""
        
    # Find the specific asset data
    asset_data = None
    for item in contrib_data:
        if item["ticker"] == clicked_ticker:
            asset_data = item
            break
            
    if not asset_data:
        return "", ""
        
    beta = asset_data["beta"]
    mvar = asset_data["mvar"]
    comp_var = asset_data["comp_var"]
    contrib_pct = asset_data["contrib_pct"]
    weight = asset_data["weight"]
    
    # Portfolio VaR can be backed out
    ptf_var = mvar / beta if beta != 0 else 0
    
    title = f"Marginal VaR Details: {clicked_ticker}"
    
    body = html.Div([
        html.H6("MARGINAL VaR DECOMPOSITION", className="text-muted small fw-bold mb-3", style={"letterSpacing": "1px"}),
        
        html.Div([
            html.Div([
                html.Span("MVaR", style={"fontSize": "24px", "fontWeight": "800", "color": "#6366f1"}),
                html.Sub("asset", style={"fontSize": "12px", "fontWeight": "700", "color": "#6366f1", "marginRight": "8px"}),
                html.Span("= ", style={"fontSize": "20px", "fontWeight": "600"}),
                html.Span("β", style={"fontSize": "20px", "fontWeight": "800", "color": "#ef4444"}),
                html.Sub("asset", style={"fontSize": "12px", "fontWeight": "700", "color": "#ef4444", "marginRight": "8px"}),
                html.Span(" × ", style={"fontSize": "20px", "fontWeight": "600"}),
                html.Span("VaR", style={"fontSize": "20px", "fontWeight": "800", "color": "#10b981"}),
                html.Sub("portfolio", style={"fontSize": "12px", "fontWeight": "700", "color": "#10b981"}),
            ], className="p-3 bg-light rounded text-center border mb-4 shadow-sm font-family-Inter d-flex align-items-center justify-content-center"),
            
            html.Table([
                html.Tbody([
                    html.Tr([
                        html.Td("Beta Coefficient (β)", className="py-2 fw-semibold text-danger text-start"),
                        html.Td(f"{beta:.4f}", className="py-2 text-end text-danger fw-bold")
                    ]),
                    html.Tr([
                        html.Td(f"Portfolio VaR ({'Monthly' if horizon == 'MONTHLY' else 'Daily'})", className="py-2 fw-semibold text-success text-start"),
                        html.Td(f"{ptf_var:.4f}%", className="py-2 text-end text-success fw-bold")
                    ]),
                    html.Tr([
                        html.Td("Marginal VaR (MVaR)", className="py-3 fw-extrabold text-primary text-start border-top", style={"fontSize": "1.1rem"}),
                        html.Td(f"{mvar:.4f}%", className="py-3 text-end text-primary fw-extrabold border-top", style={"fontSize": "1.1rem"})
                    ]),
                    html.Tr([
                        html.Td("Asset Weight in Portfolio", className="py-2 fw-semibold text-dark text-start border-top"),
                        html.Td(f"{weight:.2%}", className="py-2 text-end text-muted border-top")
                    ]),
                    html.Tr([
                        html.Td("Component VaR (Weight × MVaR)", className="py-2 fw-bold text-dark text-start"),
                        html.Td(f"{comp_var:.4f}%", className="py-2 text-end fw-bold text-dark")
                    ]),
                    html.Tr([
                        html.Td("Contribution to Total Risk (%)", className="py-2 fw-bold text-danger text-start" if contrib_pct > 15 else "py-2 fw-bold text-success text-start"),
                        html.Td(f"{contrib_pct:.2f}%", className="py-2 text-end fw-bold text-danger" if contrib_pct > 15 else "py-2 text-end fw-bold text-success")
                    ])
                ])
            ], className="w-100 font-family-Inter text-muted mb-4", style={"fontSize": "14px"}),
            
            html.Div([
                html.P([
                    html.I(className="bi bi-info-circle me-2 text-primary"),
                    "Marginal VaR measures how much the Portfolio VaR would change if you increased the weight of this asset by 1% (assuming the portfolio is rebalanced to keep 100% total weight). ",
                    "It is exactly equal to the asset's Beta multiplied by the Portfolio VaR."
                ], className="small text-muted m-0")
            ], className="p-3 bg-white border rounded shadow-sm")
        ], className="p-2")
    ])
    
    return title, body

@callback(
    [Output("var-explanation-modal-title", "children"),
     Output("var-explanation-modal-body", "children"),
     Output("var-explanation-modal", "is_open"),
     Output("var-method-aggrid-99", "cellClicked"),
     Output("var-method-aggrid-95", "cellClicked"),
     Output("var-method-aggrid-90", "cellClicked")],
    [Input("var-method-aggrid-99", "cellClicked"),
     Input("var-method-aggrid-95", "cellClicked"),
     Input("var-method-aggrid-90", "cellClicked")],
    [State("var-method-aggrid-99", "virtualRowData"),
     State("var-method-aggrid-95", "virtualRowData"),
     State("var-method-aggrid-90", "virtualRowData"),
     State("full-data-store", "data"),
     State("risk-window-selector", "value")],
    prevent_initial_call=True
)
def open_var_explanation_modal(click_99, click_95, click_90, v_data_99, v_data_95, v_data_90, store_data, window_selection):
    ctx = dash.callback_context
    if not ctx.triggered:
        return no_update, no_update, no_update, no_update, no_update, no_update
        
    trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
    
    if trigger_id == "var-method-aggrid-99":
        cell_clicked = click_99
        v_data = v_data_99
        confidence = "99%"
    elif trigger_id == "var-method-aggrid-95":
        cell_clicked = click_95
        v_data = v_data_95
        confidence = "95%"
    elif trigger_id == "var-method-aggrid-90":
        cell_clicked = click_90
        v_data = v_data_90
        confidence = "90%"
    else:
        return no_update, no_update, no_update, no_update, no_update, no_update
        
    if not cell_clicked:
        return no_update, no_update, no_update, None, None, None
        
    row_index = cell_clicked.get("rowIndex")
    if row_index is None or not v_data:
        return no_update, no_update, no_update, None, None, None
        
    try:
        row = v_data[row_index]
        method_name = row.get("method")
        portfolio_val = row.get("portfolio")
        nominal_val = row.get("nominal")
        bench_val = row.get("bench")
        diff_val = row.get("diff")
        relative_val = row.get("relative")
    except Exception:
        return no_update, no_update, no_update, None, None, None

    title = f"{method_name} - {confidence} Confidence Level"
    
    if "Historical" in method_name:
        description = (
            "The Historical VaR is a non-parametric method that makes no assumptions about the "
            "underlying probability distribution of asset returns. Instead, it uses actual historical returns "
            "over the selected period and ranks them from worst to best."
        )
        pct_worst = 100 - float(confidence.replace("%",""))
        formula = f"VaR({confidence}) = -Percentile(Historical Returns, {pct_worst:.1f}%)"
    elif "Parametric" in method_name:
        description = (
            "The Parametric (Variance-Covariance) VaR assumes that portfolio returns follow a normal distribution. "
            "It is calculated using the portfolio's mean return and standard deviation (volatility) over the window."
        )
        z_val = "2.326" if confidence == "99%" else ("1.645" if confidence == "95%" else "1.282")
        formula = f"VaR({confidence}) = -(Mean Return - {z_val} * Volatility)"
    elif "Expected Shortfall" in method_name or "CVaR" in method_name:
        description = (
            "Expected Shortfall (also known as Conditional VaR) measures the average loss in the worst case scenarios "
            "beyond the Value-at-Risk threshold. It provides a more comprehensive measure of tail risk."
        )
        pct_worst = 100 - float(confidence.replace("%",""))
        formula = f"CVaR({confidence}) = Average loss in the worst {pct_worst:.1f}% of days"
    else:
        description = ""
        formula = ""

    # Reconstruct the historical daily returns series dynamically based on parameters
    series_expander = html.Div()
    try:
        results = store_data.get('results') if store_data else None
        meta = store_data.get('metadata') if store_data else None
        if results and meta:
            df = pd.DataFrame(results)
            df['Date'] = pd.to_datetime(df['Date'])
            
            def clean_ticker(t):
                if not t: return ""
                t = str(t).strip().upper()
                for suffix in [" EQUITY", " INDEX", " CURNCY"]:
                    if t.endswith(suffix):
                        return t[:-len(suffix)].strip()
                return t
                
            price_df = df.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
            price_df = price_df.rename(columns=lambda x: clean_ticker(x))
            
            if not price_df.empty:
                all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='B')
                price_df = price_df.reindex(all_days).ffill()
                
            base_ccy = meta.get('base_ccy', 'USD')
            valid_assets = meta.get('valid_assets', [])
            
            from analysis import get_fx_mappings
            fx_map = get_fx_mappings()
            
            for asset in valid_assets:
                a_ticker = clean_ticker(asset['ticker'])
                if asset['currency'] != base_ccy:
                    fx = clean_ticker(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
                    if a_ticker in price_df.columns and fx in price_df.columns:
                        price_df[a_ticker] = price_df[a_ticker] * price_df[fx]
                        
            asset_tickers = [clean_ticker(a['ticker']) for a in valid_assets]
            weights_map = {clean_ticker(a['ticker']): float(a['weight']) for a in valid_assets}
            total_weight = sum(weights_map.values()) or 1
            
            rebased_df = price_df.copy()
            for col in rebased_df.columns:
                rebased_df[col] = (rebased_df[col] / rebased_df[col].dropna().iloc[0]) * 100
                
            is_dynamic = meta.get('is_dynamic', False)
            weights_pivot = None
            if is_dynamic:
                from analysis import _get_connection
                conn = _get_connection()
                try:
                    weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ?", conn, params=(meta.get('basket_id'),))
                    if not weights_df.empty:
                        weights_df['ticker'] = weights_df['ticker'].apply(clean_ticker)
                        weights_df['date'] = pd.to_datetime(weights_df['date'])
                        weights_pivot = weights_df.pivot(index='date', columns='ticker', values='weight')
                        weights_pivot = weights_pivot.reindex(price_df.index).ffill()
                except:
                    pass
                finally:
                    conn.close()
                    
            if is_dynamic and weights_pivot is not None:
                weights_filtered = weights_pivot
                weights_shifted = weights_filtered.shift(1).dropna(how='all')
                common_idx = price_df.index.intersection(weights_shifted.index)
                common_cols = [c for c in weights_shifted.columns if c in price_df.columns]
                asset_returns_for_risk = price_df.pct_change().dropna(how='all')
                weighted_returns_df = asset_returns_for_risk.loc[common_idx, common_cols] * weights_shifted.loc[common_idx, common_cols]
                daily_p_ret = weighted_returns_df.sum(axis=1)
            else:
                asset_returns = price_df[asset_tickers].pct_change().dropna(how='all')
                w_series = pd.Series({t: weights_map[t]/total_weight for t in asset_tickers})
                daily_p_ret = (asset_returns.fillna(0) * w_series).sum(axis=1)
                
            up_bench = meta.get('benchmark_ticker')
            if up_bench:
                up_bench = clean_ticker(up_bench)
            daily_b_ret = None
            if up_bench and up_bench in rebased_df.columns:
                bench_val = rebased_df[up_bench]
                daily_b_ret = bench_val.pct_change()
                
            if window_selection == "3M":
                max_date = daily_p_ret.index.max()
                start_date = max_date - pd.DateOffset(months=3)
                daily_p_ret = daily_p_ret[daily_p_ret.index >= start_date].dropna()
                if daily_b_ret is not None:
                    daily_b_ret = daily_b_ret[daily_b_ret.index >= start_date].dropna()
            elif window_selection == "1M":
                max_date = daily_p_ret.index.max()
                start_date = max_date - pd.DateOffset(months=1)
                daily_p_ret = daily_p_ret[daily_p_ret.index >= start_date].dropna()
                if daily_b_ret is not None:
                    daily_b_ret = daily_b_ret[daily_b_ret.index >= start_date].dropna()
            else:
                daily_p_ret = daily_p_ret.dropna()
                if daily_b_ret is not None:
                    daily_b_ret = daily_b_ret.dropna()
            
            # Construct beautiful table rows
            table_rows = []
            for date, val in daily_p_ret.sort_index(ascending=False).items():
                p_val_fmt = f"{val*100:+.3f}%"
                p_class = "py-1 text-end font-monospace text-danger" if val < 0 else "py-1 text-end font-monospace text-success"
                
                b_val_fmt = "-"
                b_class = "py-1 text-end font-monospace text-muted"
                if daily_b_ret is not None and date in daily_b_ret.index:
                    b_val = daily_b_ret.loc[date]
                    b_val_fmt = f"{b_val*100:+.3f}%"
                    b_class = "py-1 text-end font-monospace text-danger" if b_val < 0 else "py-1 text-end font-monospace text-success"
                    
                table_rows.append(html.Tr([
                    html.Td(date.strftime('%d/%m/%Y'), className="py-1 text-start font-monospace text-secondary"),
                    html.Td(p_val_fmt, className=p_class),
                    html.Td(b_val_fmt, className=b_class)
                ]))
                
            series_expander = html.Div([
                html.Details([
                    html.Summary(
                        "Show Raw Data Series",
                        className="fw-bold text-center cursor-pointer font-family-Inter",
                        style={
                            "listStyle": "none",
                            "display": "block",
                            "width": "100%",
                            "padding": "10px",
                            "backgroundColor": "#ffffff",
                            "border": "1px solid #475569",
                            "borderRadius": "6px",
                            "color": "#475569",
                            "fontSize": "14px",
                            "outline": "none",
                            "boxShadow": "0 1px 2px rgba(0,0,0,0.05)",
                            "transition": "all 0.2s ease"
                        }
                    ),
                    html.Div([
                        html.Div(f"📊 Séries temporelles utilisées pour le calcul ({len(daily_p_ret)} jours)", className="fw-bold text-dark mb-2 mt-3", style={"fontSize": "13px"}),
                        html.Div([
                            html.Table([
                                html.Thead(
                                    html.Tr([
                                        html.Th("Date", className="py-2 text-start text-muted fw-bold"),
                                        html.Th("Portfolio Return", className="py-2 text-end text-muted fw-bold"),
                                        html.Th(f"{up_bench} Return" if up_bench else "Benchmark Return", className="py-2 text-end text-muted fw-bold")
                                    ])
                                ),
                                html.Tbody(table_rows)
                            ], className="table table-hover table-sm w-100 text-muted", style={"fontSize": "12px", "borderCollapse": "collapse"})
                        ], style={"maxHeight": "240px", "overflowY": "auto", "border": "1px solid #e2e8f0", "borderRadius": "6px", "padding": "12px", "backgroundColor": "#f8fafc"})
                    ])
                ], className="mb-4")
            ])
    except Exception as ex:
        import traceback; traceback.print_exc()
        series_expander = html.Div(f"Failed to load time series: {ex}", className="text-danger small mb-4")

    details = html.Div([
        html.Div([
            html.P(description, className="lead text-muted mb-4", style={"fontSize": "15px"}),
        ]),
        
        # Formula Card
        html.Div([
            html.H6("Statistical Formula", className="fw-bold text-dark small mb-2"),
            html.Pre(formula, className="p-3 bg-light border rounded text-primary fw-bold mb-4", style={"fontFamily": "monospace", "fontSize": "13px"})
        ]),
        
        # Metrics Cards
        dbc.Row([
            dbc.Col([
                html.Div([
                    html.Div("Portfolio Value-at-Risk", className="text-muted small mb-1"),
                    html.Div(f"{portfolio_val:.3f}%" if portfolio_val is not None else "-", className="fs-4 fw-bold text-dark"),
                    html.Div(f"Nominal: {nominal_val:,.0f} $" if nominal_val is not None else "-", className="text-secondary small mt-1")
                ], className="p-3 border rounded shadow-sm bg-white text-center h-100")
            ], width=4),
            
            dbc.Col([
                html.Div([
                    html.Div("Benchmark Value-at-Risk", className="text-muted small mb-1"),
                    html.Div(f"{bench_val:.3f}%" if bench_val is not None else "-", className="fs-4 fw-bold text-secondary"),
                    html.Div(f"Nominal: {(bench_val/100)*1000000:,.0f} $" if bench_val is not None else "-", className="text-secondary small mt-1")
                ], className="p-3 border rounded shadow-sm bg-white text-center h-100")
            ], width=4),
            
            dbc.Col([
                html.Div([
                    html.Div("Active Relative Risk", className="text-muted small mb-1"),
                    html.Div(f"{relative_val:.3f}%" if relative_val is not None else "-", className="fs-4 fw-bold text-primary"),
                    html.Div(f"Active Diff: {diff_val:+.0f} bps" if diff_val is not None else "-", className="text-secondary small mt-1")
                ], className="p-3 border rounded shadow-sm bg-white text-center h-100")
            ], width=4),
        ], className="g-3 mb-4"),
        
        # Plain English Interpretation
        html.Div([
            html.H6("Interpretation", className="fw-bold text-dark small mb-2"),
            html.Div([
                html.P([
                    f"Based on this calculation, there is a ",
                    html.Strong(f"{confidence}"),
                    " probability that the portfolio will not lose more than ",
                    html.Strong(f"{portfolio_val:.3f}%"),
                    " of its value (or ",
                    html.Strong(f"{nominal_val:,.0f} $"),
                    f" on a $1,000,000 portfolio) over a single daily trading horizon (or monthly if scaled)."
                ])
            ], className="p-3 bg-light border rounded text-dark", style={"fontSize": "13px"})
        ], className="mb-4"),

        # Series Expander placed cleanly below Interpretation!
        series_expander
    ])

    return title, details, True, None, None, None


@callback(
    Output("beta-tester-result", "children"),
    Input("btn-calculate-beta", "n_clicks"),
    [State("beta-tester-ticker", "value"),
     State("full-data-store", "data"),
     State("risk-window-selector", "value"),
     State("risk-horizon-selector", "value")],
    prevent_initial_call=True
)
def calculate_arbitrary_beta(n_clicks, target_ticker, store_data, window_selection, horizon):
    if n_clicks is None or not target_ticker:
        return no_update

    if not store_data:
        return html.Div("No portfolio data available. Please run a backtest first.", className="text-danger mt-2")

    try:
        results = store_data.get('results')
        meta = store_data.get('metadata')
        if not results or not meta:
            return html.Div("Portfolio data is empty or invalid.", className="text-danger mt-2")

        cleaned_input = target_ticker.strip().upper()
        fetched_ticker = cleaned_input
        if not cleaned_input.endswith(" EQUITY") and not cleaned_input.endswith(" INDEX") and not cleaned_input.endswith(" CURNCY"):
            if " " in cleaned_input:
                fetched_ticker = f"{cleaned_input} EQUITY"
            else:
                fetched_ticker = f"{cleaned_input} INDEX"

        def clean_ticker_full(t):
            if not t: return ""
            t = str(t).strip().upper()
            for suffix in [" EQUITY", " INDEX", " CURNCY"]:
                if t.endswith(suffix):
                    return t[:-len(suffix)].strip()
            return t

        df = pd.DataFrame(results)
        df['Date'] = pd.to_datetime(df['Date'])
        price_df = df.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
        price_df = price_df.rename(columns=lambda x: clean_ticker_full(x))
        
        if not price_df.empty:
            all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='B')
            price_df = price_df.reindex(all_days).ffill()
            
        base_ccy = meta.get('base_ccy', 'USD')
        valid_assets = meta.get('valid_assets', [])
        for a in valid_assets:
            a['ticker'] = clean_ticker_full(a['ticker'])
            
        from analysis import get_fx_mappings
        fx_map = get_fx_mappings()
        
        for asset in valid_assets:
            if asset['currency'] != base_ccy:
                fx = clean_ticker_full(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
                if asset['ticker'] in price_df.columns and fx in price_df.columns:
                    price_df[asset['ticker']] = price_df[asset['ticker']] * price_df[fx]
                    
        asset_tickers = [a['ticker'] for a in valid_assets]
        weights_map = {a['ticker']: float(a['weight']) for a in valid_assets}
        total_weight = sum(weights_map.values()) or 1
        
        if meta.get('is_dynamic'):
            from analysis import _get_connection
            conn = _get_connection()
            weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ?", conn, params=(meta.get('basket_id'),))
            conn.close()
            
            if not weights_df.empty:
                weights_df['ticker'] = weights_df['ticker'].apply(clean_ticker_full)
                weights_df['date'] = pd.to_datetime(weights_df['date'])
                latest_date = weights_df['date'].max()
                latest_w = weights_df[weights_df['date'] == latest_date].set_index('ticker')['weight']
                weights_map = {t: float(latest_w[t]) for t in latest_w.index if t in asset_tickers}
                total_weight = sum(weights_map.values()) or 1

        asset_returns_full = price_df[asset_tickers].pct_change().dropna(how='all')
        max_date = asset_returns_full.index.max()

        if window_selection == "3M":
            start_date = max_date - pd.DateOffset(months=3)
            window_label = "Last 3 Months"
        elif window_selection == "1M":
            start_date = max_date - pd.DateOffset(months=1)
            window_label = "Last 1 Month"
        else:
            start_date = None
            window_label = "Entire Period"

        if start_date is not None:
            price_df_modal = price_df.copy()
            price_sub = price_df_modal[price_df_modal.index >= start_date]
            if not price_sub.empty:
                loc = price_df_modal.index.get_loc(price_sub.index.min())
                price_df_modal = price_df_modal.iloc[loc - 1:] if loc > 0 else price_sub
        else:
            price_df_modal = price_df.copy()

        asset_returns = price_df_modal[asset_tickers].pct_change().dropna(how='all')
        w_series = pd.Series({t: weights_map.get(t, 0.0)/total_weight for t in asset_tickers})
        daily_p_ret = (asset_returns.fillna(0) * w_series).sum(axis=1)

        clean_target = clean_ticker_full(fetched_ticker)
        price_series = None
        matched_col = None
        for col in price_df.columns:
            if clean_ticker_full(col) == clean_target:
                matched_col = col
                break
                
        if matched_col:
            price_series = price_df[matched_col]
        else:
            start_date_str = price_df.index.min().strftime('%Y-%m-%d')
            end_date_str = price_df.index.max().strftime('%Y-%m-%d')
            
            from analysis import run_analysis
            results_single, logs_single = run_analysis([fetched_ticker], start_date_str, end_date_str, "D")
            
            if not results_single:
                return html.Div(f"Error: Could not retrieve price history for '{fetched_ticker}' from cache or Bloomberg.", className="text-danger mt-2")
                
            df_single = pd.DataFrame(results_single)
            df_single['Date'] = pd.to_datetime(df_single['Date'])
            df_single = df_single.drop_duplicates(subset=['Date', 'Ticker']).set_index('Date').sort_index()
            price_series = df_single['Price']

        price_series = price_series.reindex(price_df.index).ffill()
        target_returns = price_series.pct_change()

        if start_date is not None:
            target_returns = target_returns[target_returns.index >= start_date]

        aligned = pd.concat([target_returns, daily_p_ret], axis=1).dropna()
        aligned.columns = ['Asset', 'Portfolio']

        if aligned.empty or len(aligned) < 2:
            return html.Div("Insufficient historical overlap data between the asset and portfolio for the selected period.", className="text-warning mt-2")

        cov_daily = aligned['Asset'].cov(aligned['Portfolio'])
        var_daily_p = aligned['Portfolio'].var()
        
        beta = cov_daily / var_daily_p if var_daily_p > 0 else 0
        corr = aligned['Asset'].corr(aligned['Portfolio'])
        r_squared = corr ** 2
        
        std_daily_a = aligned['Asset'].std()
        std_daily_p = aligned['Portfolio'].std()
        
        std_ann_a = std_daily_a * np.sqrt(252) * 100
        std_ann_p = std_daily_p * np.sqrt(252) * 100

        x_val = aligned['Portfolio'] * 100
        y_val = aligned['Asset'] * 100
        slope, intercept = np.polyfit(x_val, y_val, 1)
        
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=x_val,
            y=y_val,
            mode='markers',
            name='Daily Returns',
            text=aligned.index.strftime('%Y-%m-%d').tolist(),
            marker=dict(color='rgba(14, 165, 233, 0.5)', size=6, line=dict(color='white', width=0.5)),
            hovertemplate="<b>Date: %{text}</b><br>Portfolio: %{x:+.2f}%<br>Asset: %{y:+.2f}%<extra></extra>"
        ))
        
        x_line = np.linspace(x_val.min(), x_val.max(), 100)
        y_line = slope * x_line + intercept
        fig.add_trace(go.Scatter(
            x=x_line,
            y=y_line,
            mode='lines',
            name=f'Beta fit line (Slope = {slope:.3f})',
            line=dict(color='#ef4444', width=2.5),
            hovertemplate="Portfolio: %{x:+.2f}%<br>Fitted Asset: %{y:+.2f}%<extra></extra>"
        ))
        
        fig.update_layout(
            xaxis_title="Portfolio Daily Return (%)",
            yaxis_title=f"{fetched_ticker} Daily Return (%)",
            template="plotly_white",
            font_family="Inter",
            height=380,
            margin=dict(t=10, b=20, l=20, r=20),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )

        def make_metric_card(label, val_str, color="text-primary"):
            return dbc.Col(dbc.Card([
                dbc.CardBody([
                    html.H6(label, className="text-muted small mb-2", style={"letterSpacing": "1px", "fontWeight": "600"}),
                    html.H3(val_str, className=f"{color} mb-0 fw-bold")
                ])
            ], className="border-0 shadow-sm h-100"), className="col-md-3")

        metrics_row = dbc.Row([
            make_metric_card("BETA VS PORTFOLIO", f"{beta:.3f}", "text-primary"),
            make_metric_card("CORRELATION (R)", f"{corr:.4f}", "text-info"),
            make_metric_card("R-SQUARED (R²)", f"{r_squared:.2%}", "text-success"),
            make_metric_card("ANN. VOLATILITY", f"{std_ann_a:.2f}%", "text-warning")
        ], className="g-3 mb-4 mt-1")

        result_layout = html.Div([
            html.Hr(className="my-4"),
            html.H6(f"BETA RESULTS FOR '{fetched_ticker}' VS PORTFOLIO ({window_label})", className="fw-bold text-dark mb-3"),
            metrics_row,
            dbc.Row([
                dbc.Col([
                    html.Div([
                        dcc.Graph(figure=fig)
                    ], className="border rounded bg-light p-2")
                ], width=7),
                dbc.Col([
                    html.Div([
                        html.H6("BETA ANALYSIS DETAILS", className="text-muted small fw-bold mb-3"),
                        html.Table([
                            html.Tbody([
                                html.Tr([
                                    html.Td("Asset Ticker", className="py-2 fw-semibold text-dark text-start"),
                                    html.Td(fetched_ticker, className="py-2 text-end text-muted fw-bold")
                                ]),
                                html.Tr([
                                    html.Td("Analysis Period", className="py-2 fw-semibold text-dark text-start"),
                                    html.Td(f"{aligned.index.min().strftime('%Y-%m-%d')} to {aligned.index.max().strftime('%Y-%m-%d')}", className="py-2 text-end text-muted")
                                ]),
                                html.Tr([
                                    html.Td("Number of Trading Days", className="py-2 fw-semibold text-dark text-start"),
                                    html.Td(f"{len(aligned)} days", className="py-2 text-end text-muted")
                                ]),
                                html.Tr([
                                    html.Td("Portfolio Volatility (Ann.)", className="py-2 fw-semibold text-dark text-start"),
                                    html.Td(f"{std_ann_p:.2f}%", className="py-2 text-end text-muted")
                                ]),
                                html.Tr([
                                    html.Td("Systematic Risk (Beta × Vol_p)", className="py-2 fw-semibold text-dark text-start"),
                                    html.Td(f"{abs(beta) * std_ann_p:.2f}%", className="py-2 text-end text-muted")
                                ]),
                                html.Tr([
                                    html.Td("Idiosyncratic Risk (Ann.)", className="py-2 fw-semibold text-dark text-start"),
                                    html.Td(f"{np.sqrt(max(0, 1 - r_squared)) * std_ann_a:.2f}%", className="py-2 text-end text-muted")
                                ])
                            ])
                        ], className="table table-sm table-borderless mb-0")
                    ], className="p-3 border rounded h-100 bg-white shadow-sm")
                ], width=5)
            ], className="g-4")
        ])

        return result_layout

    except Exception as e:
        import traceback
        traceback.print_exc()
        return html.Div(f"An error occurred while calculating Beta: {e}", className="text-danger mt-2")
