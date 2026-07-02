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

def _render_bloomberg_logs(logs: list[str]) -> list:
    timestamp = datetime.now().strftime('%H:%M:%S')
    return [
        html.Div([
            html.Span(f"[{timestamp}] ", style={"color": "#64748b", "marginRight": "8px"}),
            html.Span(f"> {log}"),
        ], style={"marginBottom": "2px", "borderBottom": "1px solid rgba(255,255,255,0.05)"})
        for log in reversed(logs)
    ]

def _build_portfolio_kpi(label: str, value: str, color_class: str = ""):
    return dbc.Col(dbc.Card([
        dbc.CardBody([
            html.H6(label, className="text-muted small mb-2", style={"letterSpacing": "1px", "fontWeight": "600"}),
            html.H2(value, className=f"{color_class} mb-0", style={"fontWeight": "800"}),
        ])
    ], className="border-0 shadow-sm h-100"), className="col")

def _build_interactive_stock_kpi(label: str, value: str, color_class: str = "", ticker: str = ""):
    return html.Div(
        dbc.Card([
            dbc.CardBody([
                html.H6(label, className="text-muted mb-1", style={"fontSize": "0.65rem", "fontWeight": "700", "whiteSpace": "nowrap", "overflow": "hidden", "textOverflow": "ellipsis"}),
                html.H5(value, className=f"{color_class} mb-0", style={"fontWeight": "700", "fontSize": "1.1rem"}),
            ], className="p-3 text-center")
        ], className="border-0 kpi-interactive-card h-100"),
        id={"type": "kpi-card", "index": ticker}, 
        n_clicks=0,
        style={"cursor": "pointer", "transition": "transform 0.2s"}
    )

def _heatmap_pair_row(fig_p, fig_b, graph_id: str | None = None):
    kwargs = {"id": graph_id} if graph_id else {}
    if fig_b is None:
        return dcc.Graph(figure=fig_p, className="shadow-sm rounded bg-white p-3", **kwargs)
    return dbc.Row([
        dbc.Col(dcc.Graph(figure=fig_p, className="shadow-sm rounded bg-white p-3", **kwargs), width=6),
        dbc.Col(dcc.Graph(figure=fig_b, className="shadow-sm rounded bg-white p-3"), width=6),
    ], className="g-3")


def _render_complete_dashboard(results, meta, basket_id=None):
    """Main rendering engine for the backtest dashboard."""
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
        
        local_price_df = price_df.copy()
        
        base_ccy = meta.get('base_ccy', 'USD')
        valid_assets = meta.get('valid_assets', [])
        for a in valid_assets:
            a['ticker'] = clean_ticker(a['ticker'])
            
        up_bench = clean_ticker(meta.get('bench_ticker', 'SPX INDEX'))
        bench_ccy = meta.get('bench_ccy', 'USD')
        
        from analysis import get_fx_mappings
        fx_map = get_fx_mappings()
        
        for asset in valid_assets:
            if asset['currency'] != base_ccy:
                fx = clean_ticker(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
                if asset['ticker'] in price_df.columns and fx in price_df.columns:
                    price_df[asset['ticker']] = price_df[asset['ticker']] * price_df[fx]
        
        if up_bench and bench_ccy != base_ccy:
            fx = clean_ticker(fx_map.get(bench_ccy, f"{bench_ccy}{base_ccy} CURNCY"))
            if up_bench in price_df.columns and fx in price_df.columns:
                price_df[up_bench] = price_df[up_bench] * price_df[fx]

        asset_tickers = [a['ticker'] for a in valid_assets]
        weights_map = {a['ticker']: float(a['weight']) for a in valid_assets}
        total_weight = sum(weights_map.values()) or 1
        
        p_returns_for_spread = None
        weights_pivot = None
        if meta.get('is_dynamic'):
            from analysis import _get_connection
            conn = _get_connection()
            weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ?", conn, params=(meta.get('basket_id'),))
            conn.close()
            
            if not weights_df.empty:
                weights_df['ticker'] = weights_df['ticker'].apply(clean_ticker)
                weights_df['date'] = pd.to_datetime(weights_df['date'])
                weights_pivot = weights_df.pivot(index='date', columns='ticker', values='weight')
                
                # Align with price_df
                weights_pivot = weights_pivot.reindex(price_df.index).ffill()
                
                # Calculate daily returns
                asset_returns = price_df.pct_change()
                
                # Shift weights to use yesterday's weights for today's return
                weights_shifted = weights_pivot.shift(1)
                
                # Calculate portfolio return
                p_returns = (asset_returns * weights_shifted).sum(axis=1)
                
                # Filter to days where we have weights
                valid_mask = weights_shifted.dropna(how='all').index
                p_returns = p_returns[p_returns.index.isin(valid_mask)]
                p_returns_for_spread = p_returns
                
                # Reconstruct portfolio value
                portfolio_val = (1 + p_returns.fillna(0)).cumprod() * 100
                portfolio_val = portfolio_val.reindex(price_df.index).ffill()
                first_valid_date = p_returns.index.min() if not p_returns.empty else None
                if first_valid_date is not None:
                    portfolio_val.loc[portfolio_val.index < first_valid_date] = 100.0
                else:
                    portfolio_val = portfolio_val.bfill()
            else:
                portfolio_val = pd.Series(100.0, index=price_df.index)
                
            rebased_df = pd.DataFrame(index=price_df.index)
            for ticker in price_df.columns:
                series = price_df[ticker]
                first_valid = series.first_valid_index()
                if first_valid is not None:
                    base_price = series.loc[first_valid]
                    rebased_df[ticker] = (series / base_price) * 100 if base_price != 0 else 0
        else:
            rebased_df = pd.DataFrame(index=price_df.index)
            for ticker in price_df.columns:
                series = price_df[ticker]
                first_valid = series.first_valid_index()
                if first_valid is not None:
                    base_price = series.loc[first_valid]
                    rebased_df[ticker] = (series / base_price) * 100 if base_price != 0 else 0
                else:
                    rebased_df[ticker] = np.nan

            portfolio_val = pd.Series(0.0, index=price_df.index, dtype=float)
            for ticker, weight in weights_map.items():
                if ticker in rebased_df.columns:
                    portfolio_val += rebased_df[ticker].fillna(0) * (weight / total_weight)

        bench_val = rebased_df[up_bench] if up_bench and up_bench in rebased_df.columns else None
        daily_p_ret = portfolio_val.pct_change().dropna()
        daily_b_ret = bench_val.pct_change().dropna() if bench_val is not None else None

        # Calculate VaR & risk metrics using the modularized engine
        pp95, store_data, hp95, hp99 = calculate_risk_metrics(
            daily_p_ret, 
            daily_b_ret, 
            asset_tickers, 
            weights_map, 
            price_df, 
            total_weight, 
            up_bench
        )

        # Build VaR histogram
        fig_var_hist = go.Figure()
        fig_var_hist.add_trace(go.Histogram(
            x=daily_p_ret * 100,
            name="Portfolio",
            xbins=dict(size=0.15),
            marker_color='#6366f1',
            opacity=0.6,
            showlegend=True
        ))
        if daily_b_ret is not None and not daily_b_ret.empty:
            fig_var_hist.add_trace(go.Histogram(
                x=daily_b_ret * 100,
                name=up_bench,
                xbins=dict(size=0.15),
                marker_color='#94a3b8',
                opacity=0.4,
                showlegend=True
            ))
            
        fig_var_hist.add_vline(
            x=-hp95, 
            line_dash="dash", 
            line_color="#f59e0b", 
            line_width=2,
            annotation_text="95% VaR",
            annotation_position="top left",
            annotation_font=dict(color="#f59e0b", size=10)
        )
        fig_var_hist.add_vline(
            x=-hp99, 
            line_dash="dash", 
            line_color="#ef4444", 
            line_width=2,
            annotation_text="99% VaR",
            annotation_position="top left",
            annotation_font=dict(color="#ef4444", size=10)
        )
        
        fig_var_hist.update_layout(
            xaxis_title="Daily Return (%)",
            yaxis_title="Number of Days",
            template="plotly_white",
            font_family="Inter",
            barmode="overlay",
            margin=dict(t=20, b=20, l=20, r=20),
            height=300,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )

        asset_returns_for_risk = price_df.pct_change().dropna()
        if meta.get('is_dynamic') and weights_pivot is not None:
            weights_shifted_rc = weights_pivot.shift(1).dropna(how='all')
            common_idx = asset_returns_for_risk.index.intersection(weights_shifted_rc.index)
            common_cols = [c for c in weights_shifted_rc.columns if c in asset_returns_for_risk.columns]
            weighted_returns_df = asset_returns_for_risk.loc[common_idx, common_cols] * weights_shifted_rc.loc[common_idx, common_cols]
        else:
            weighted_returns_df = pd.DataFrame(index=asset_returns_for_risk.index)
            for ticker, weight in weights_map.items():
                if ticker in asset_returns_for_risk.columns:
                    weighted_returns_df[ticker] = asset_returns_for_risk[ticker] * (weight / total_weight)
                    
        fig_risk_contribution = build_risk_contribution_chart(weighted_returns_df, daily_p_ret, weights_map)

        rpl_val = None
        rpl_series = None
        basket_id_resolved = None
        is_dynamic = False
        
        if basket_id:
            try:
                basket_id_resolved = int(basket_id)
            except: pass
            
        if not basket_id_resolved and meta:
            basket_id_resolved = meta.get('basket_id')
            
        if basket_id_resolved:
            try:
                basket_id_resolved = int(basket_id_resolved)
            except: pass
            
            # Query db to check if it's dynamic
            from analysis import _get_connection
            conn = _get_connection()
            try:
                res = conn.execute("SELECT is_dynamic FROM baskets WHERE id = ?", (basket_id_resolved,)).fetchone()
                if res and res[0]:
                    is_dynamic = True
            except: pass
            finally:
                conn.close()

        if is_dynamic and basket_id_resolved:
            from analysis import get_dynamic_prices
            rpl_df = get_dynamic_prices(basket_id_resolved)
            if rpl_df is not None and not rpl_df.empty:
                rpl_df['date'] = pd.to_datetime(rpl_df['date'])
                rpl_df = rpl_df.set_index('date').sort_index()
                common_idx = portfolio_val.index.intersection(rpl_df.index)
                if not common_idx.empty:
                    rpl_series = rpl_df.loc[common_idx, 'price']
                    rpl_val = (rpl_series / rpl_series.iloc[0]) * 100

        fig_performance = build_performance_chart(rebased_df, portfolio_val, bench_val, base_ccy, up_bench, show_constituents=True, rpl_val=rpl_val)
        
        fig_daily_spread = None
        if is_dynamic and basket_id_resolved and rpl_series is not None:
            rpl_pct = rpl_series.pct_change().dropna()
            from charts.daily_spread import build_daily_spread_chart
            fig_daily_spread = build_daily_spread_chart(p_returns_for_spread if p_returns_for_spread is not None else daily_p_ret, rpl_pct)
        
        for trace in fig_performance.data:
            if trace.name not in ["PORTFOLIO", "ISIN RPL (NAV)"] and not trace.name.startswith("BENCH"):
                trace.showlegend = False
                
        fig_drawdown, max_dd = build_drawdown_chart(portfolio_val, bench_val)
        fig_volatility, avg_vol, sharpe = build_volatility_chart(daily_p_ret, daily_b_ret)
        
        fig_hm_ret_p, fig_hm_ret_b = build_returns_heatmaps(portfolio_val, bench_val, up_bench)
        fig_hm_vol_p, fig_hm_vol_b = build_volatility_heatmaps(daily_p_ret, daily_b_ret, up_bench)
        fig_hm_sharpe_p, fig_hm_sharpe_b = build_sharpe_heatmaps(daily_p_ret, daily_b_ret, up_bench)
        
        price_df_filtered = price_df[[c for c in asset_tickers if c in price_df.columns]]
        fig_corr = build_static_correlation_matrix(price_df_filtered)

        factor_returns_df = pd.DataFrame(index=daily_p_ret.index)
        for f in meta.get('active_factors', []):
            num, den = clean_ticker(f.get('ticker_num', '')), clean_ticker(f.get('ticker_den', ''))
            if num in price_df.columns:
                if den == '1' or not den:
                    factor_returns_df[f.get('name', num)] = price_df[num].pct_change().dropna() * 100
                elif den in price_df.columns:
                    factor_returns_df[f.get('name', f"{num}/{den}")] = (price_df[num] / price_df[den]).pct_change().dropna() * 100
        
        # Regression calculations removed (now dynamically handled in update_regression_results callback)

        portfolio_val_clean = portfolio_val.dropna()
        total_return = 0.0
        if not portfolio_val_clean.empty:
            total_return = (portfolio_val_clean.iloc[-1] / portfolio_val_clean.iloc[0] - 1) * 100
        
        portfolio_kpis = [
            _build_portfolio_kpi("TOTAL RETURN", f"{total_return:.2f}%", "text-success" if total_return >= 0 else "text-danger"),
            _build_portfolio_kpi("MAX DRAWDOWN", f"{max_dd:.2f}%", "text-danger"),
            _build_portfolio_kpi("ANN. VOLATILITY", f"{avg_vol:.2f}%", "text-primary"),
            _build_portfolio_kpi("SHARPE RATIO", f"{sharpe:.2f}"),
        ]

        bar_data = []
        for ticker in asset_tickers:
            if ticker in rebased_df.columns:
                series = rebased_df[ticker].dropna()
                if not series.empty:
                    s_perf = (series.iloc[-1] / 100 - 1) * 100
                    weight = weights_map.get(ticker, 0) * 100
                    if weight > 0:
                        bar_data.append({
                            'ticker': ticker,
                            'weight': weight,
                            'perf': s_perf
                        })
                        
        # Sort in descending order of weight
        bar_data = sorted(bar_data, key=lambda x: x['weight'], reverse=True)
        
        fig_bar = go.Figure()
        if len(bar_data) > 0:
            tickers = [x['ticker'] for x in bar_data]
            weights = [x['weight'] for x in bar_data]
            perfs = [x['perf'] for x in bar_data]
            
            max_abs_perf = max([abs(p) for p in perfs] + [1])
            
            fig_bar = go.Figure(go.Bar(
                x=weights,
                y=tickers,
                orientation='h',
                marker=dict(
                    color=perfs,
                    colorscale=[[0, '#ef4444'], [0.5, '#f8fafc'], [1, '#10b981']],
                    cmin=-max_abs_perf,
                    cmax=max_abs_perf,
                    showscale=False,
                    line=dict(width=1, color='rgba(255,255,255,0.6)')
                ),
                text=[f"  {w:.1f}% ({p:+.1f}%)" for w, p in zip(weights, perfs)],
                textposition='outside',
                hovertemplate="<b>%{y}</b><br>Weight: %{x:.1f}%<br>Performance: %{marker.color:+.2f}%<extra></extra>"
            ))
            
            fig_bar.update_layout(
                xaxis=dict(
                    title="Weight (%)",
                    showgrid=True,
                    gridcolor="#f1f5f9",
                    zeroline=False,
                    range=[0, max(weights) * 1.3] if weights else None
                ),
                yaxis=dict(
                    title="",
                    autorange="reversed",
                    showgrid=False
                ),
                margin=dict(t=10, l=10, r=120, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_family="Inter",
                template="plotly_white",
                height=450
            )

        display_tickers = [t for t in asset_tickers if t in local_price_df.columns]
        if up_bench and up_bench in local_price_df.columns: display_tickers.append(up_bench)
            
        df_local_display = local_price_df[display_tickers].reset_index()
        df_local_display['index'] = df_local_display['index'].dt.strftime('%Y-%m-%d')
        df_local_display = df_local_display.rename(columns={'index': 'Date'}).sort_values('Date', ascending=False).round(4)
        
        display_tickers_base = [t for t in asset_tickers if t in price_df.columns]
        if up_bench and up_bench in price_df.columns: display_tickers_base.append(up_bench)
            
        df_base_display = price_df[display_tickers_base].reset_index()
        df_base_display['index'] = df_base_display['index'].dt.strftime('%Y-%m-%d')
        df_base_display = df_base_display.rename(columns={'index': 'Date'}).sort_values('Date', ascending=False).round(4)
        
        def build_ag_grid(df, title):
            return html.Div([
                dag.AgGrid(
                    rowData=df.to_dict("records"),
                    columnDefs=[{"field": c} for c in df.columns],
                    defaultColDef={"sortable": True, "filter": True, "resizable": True},
                    style={"height": "350px"},
                    className="ag-theme-balham"
                )
            ], className="mb-4")
 
        tab_perf = dbc.Tab(
            html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.Label("Window:", className="fw-bold text-muted me-3 small mb-0", style={"fontSize": "11px"}),
                            dbc.RadioItems(
                                id="perf-window-selector",
                                options=[
                                    {"label": "1D", "value": "1D"},
                                    {"label": "WTD", "value": "WTD"},
                                    {"label": "MTD", "value": "MTD"},
                                    {"label": "YTD", "value": "YTD"},
                                    {"label": "ITD", "value": "ITD"}
                                ],
                                value="ITD",
                                inline=True,
                                style={
                                    "display": "inline-block",
                                    "fontSize": "12px",
                                    "fontWeight": "600"
                                }
                            )
                        ], className="d-flex align-items-center bg-light p-2 rounded shadow-sm", style={"maxWidth": "650px"})
                    ], width=12)
                ], className="mb-3 mt-3 g-3"),

                html.Div(
                    dbc.Row(portfolio_kpis, className="g-3 mb-4"),
                    id="portfolio-kpis-container"
                ),
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.Div(
                                dcc.Graph(id="perf-graph", figure=fig_performance, style={"height": "480px"}),
                                id="perf-graph-container"
                            ),
                            html.Div(
                                id="daily-spread-container",
                                children=[
                                    dcc.Graph(
                                        id="daily-spread-graph",
                                        figure=fig_daily_spread if fig_daily_spread is not None else go.Figure(),
                                        style={"height": "250px", "marginTop": "20px"}
                                    )
                                ],
                                style={"display": "block" if fig_daily_spread is not None else "none"}
                            )
                        ], className="shadow-sm rounded bg-white p-4"),
                    ], width=8),
                    dbc.Col([
                        html.Div([
                            html.H6("Constituents Weights & Perf", className="text-muted small fw-bold mb-2"),
                            html.Div(
                                dcc.Graph(
                                    id="perf-bar-chart",
                                    figure=fig_bar,
                                    config={'displayModeBar': False},
                                    style={"height": "460px"}
                                ),
                                id="perf-bar-chart-container"
                            )
                        ], className="shadow-sm rounded bg-white p-3 h-100")
                    ], width=4),
                ], className="mb-5 g-4"),
                dbc.Row([
                    dbc.Col([
                        html.Div(
                            dcc.Graph(id="drawdown-graph", figure=fig_drawdown, style={"height": "400px"}),
                            id="drawdown-graph-container",
                            className="shadow-sm rounded bg-white p-3"
                        )
                    ], width=6),
                    dbc.Col([
                        html.Div(
                            dcc.Graph(id="volatility-graph", figure=fig_volatility, style={"height": "400px"}),
                            id="volatility-graph-container",
                            className="shadow-sm rounded bg-white p-3"
                        )
                    ], width=6),
                ], className="mb-4 g-4"),

                # Portfolio News Row
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.Div([
                                html.H5("News", className="fw-bold text-muted mb-0 small"),
                                html.Div([
                                    dcc.Dropdown(
                                        id="ptf-news-source-filter",
                                        options=[],
                                        value=[],
                                        multi=True,
                                        placeholder="Sources",
                                        className="shadow-sm",
                                        style={"minWidth": "220px", "position": "relative", "zIndex": "9999"}
                                    ),
                                    dcc.Dropdown(
                                        id="ptf-news-company-filter",
                                        options=[{"label": t, "value": t} for t in asset_tickers],
                                        value=[],
                                        multi=True,
                                        placeholder="All portfolio companies",
                                        className="shadow-sm",
                                        style={"minWidth": "280px", "position": "relative", "zIndex": "9999"}
                                    )
                                ], className="d-flex align-items-center", style={"gap": "12px", "overflow": "visible"})
                            ], className="d-flex justify-content-between align-items-center mb-3", style={"gap": "16px", "overflow": "visible"}),
                            dbc.Row([
                                dbc.Col([
                                    html.Div([
                                        html.H6("Latest Portfolio News", className="text-muted small fw-bold mb-2"),
                                        dcc.Loading(html.Div(id="ptf-news-list-container"), type="circle")
                                    ], className="h-100")
                                ], width=7),
                                dbc.Col([
                                    html.Div([
                                        html.H6("Official Earnings Calendar", className="text-muted small fw-bold mb-2"),
                                        dcc.Loading(html.Div(id="ptf-earnings-calendar-container"), type="circle")
                                    ], className="h-100 border-start ps-4")
                                ], width=5),
                            ], className="g-4")
                        ], className="shadow-sm rounded bg-white p-4")
                    ], width=12)
                ], className="mb-5 g-4"),
            ]),
            label="Performance", tab_id="tab-perf", tabClassName="fw-bold"
        )

        tab_attrib = dbc.Tab(
            html.Div([
                html.Div([html.H5("Monthly Returns", className="fw-bold text-muted mb-3 small"), _heatmap_pair_row(fig_hm_ret_p, fig_hm_ret_b, graph_id="heatmap-returns")], className="mb-5 mt-4"),
                html.Div([
                    html.Div([
                        html.H5("Monthly Performance Attribution", className="fw-bold text-muted mb-0 small"),
                        dcc.Dropdown(
                            id="attribution-month-selector",
                            placeholder="Select Month...",
                            clearable=False,
                            className="shadow-sm",
                            style={"width": "200px", "position": "relative", "zIndex": "9999"}
                        )
                    ], className="d-flex justify-content-between align-items-center mb-4"),
                    html.Div(id="inline-attribution-container")
                ], className="mb-2"),
            ], className="shadow-sm rounded bg-white p-4 mb-5 mt-3", style={"overflow": "visible"}),
            label="Attribution", tab_id="tab-attrib", tabClassName="fw-bold"
        )

        tab_factors = dbc.Tab(
            html.Div([
                html.Div([
                    dbc.Row([
                        dbc.Col([
                            html.Label("Regression Window:", className="fw-bold small text-muted mb-2", style={"fontSize": "11px"}),
                            dcc.Dropdown(
                                id="regression-window-selector",
                                options=[
                                    {"label": "ITD (Inception To Date)", "value": "ITD"},
                                    {"label": "3 Months", "value": "3M"},
                                    {"label": "1 Month", "value": "1M"}
                                ],
                                value="3M",
                                clearable=False,
                                className="mb-3 shadow-sm"
                            )
                        ], width=6)
                    ], className="mb-4 g-3", style={"maxWidth": "300px"}),
                    
                    html.H5("Portfolio Factor Exposure", className="fw-bold text-muted mb-3 mt-2 small"),
                    dbc.Row([
                        dbc.Col(html.Div(id="portfolio-bench-regression-container", className="shadow-sm rounded bg-white p-4 h-100"), width=5),
                        dbc.Col(html.Div(id="portfolio-factor-regression-container", className="shadow-sm rounded bg-white p-4 h-100"), width=7),
                    ], className="g-4 mb-5"),

                    html.Hr(className="mb-5"),

                    dbc.Row([
                        dbc.Col([
                            html.Label("Stock Target:", className="fw-bold small text-muted mb-2", style={"fontSize": "11px"}),
                            dcc.Dropdown(
                                id="regression-target-selector",
                                options=[{"label": t, "value": t} for t in asset_tickers],
                                value=asset_tickers[0] if asset_tickers else None,
                                clearable=False,
                                className="mb-3 shadow-sm"
                            )
                        ], width=6)
                    ], className="mb-4 g-3", style={"maxWidth": "300px"}),
                    
                    html.H5("Stock Factor Exposure", className="fw-bold text-muted mb-3 mt-2 small"),
                    dbc.Row([
                        dbc.Col(html.Div(id="stock-bench-regression-container", className="shadow-sm rounded bg-white p-4 h-100"), width=5),
                        dbc.Col(html.Div(id="stock-factor-regression-container", className="shadow-sm rounded bg-white p-4 h-100"), width=7),
                    ], className="g-4")
                ], className="mb-5 mt-4"),

            ]),
            label="Factors", tab_id="tab-factors", tabClassName="fw-bold"
        )

        tab_var = dbc.Tab(
            html.Div([
                dcc.Store(id="var-calculated-metrics-store", data=store_data),
                dbc.Row([
                    dbc.Col([
                        html.Label("Analysis Horizon:", className="fw-bold small text-muted mb-2", style={"fontSize": "11px"}),
                        dcc.Dropdown(
                            id="risk-horizon-selector",
                            options=[
                                {"label": "Daily", "value": "DAILY"},
                                {"label": "Monthly (\u221a21)", "value": "MONTHLY"}
                            ],
                            value="DAILY",
                            clearable=False,
                            className="mb-3 shadow-sm"
                        )
                    ], width=6),
                    dbc.Col([
                        html.Label("Risk/Beta Window:", className="fw-bold small text-muted mb-2", style={"fontSize": "11px"}),
                        dcc.Dropdown(
                            id="risk-window-selector",
                            options=[
                                {"label": "3 Months (Default)", "value": "3M"},
                                {"label": "1 Month", "value": "1M"},
                                {"label": "Entire Period", "value": "ITD"}
                            ],
                            value="3M",
                            clearable=False,
                            className="mb-3 shadow-sm"
                        )
                    ], width=6)
                ], className="mb-4 g-3 mt-4", style={"maxWidth": "500px"}),

                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.Div(id="left-var-table-container")
                        ], className="shadow-sm rounded bg-white p-4 h-100")
                    ], width=6),
                    
                    dbc.Col([
                        html.Div([
                            html.H5("Asset Risk Contribution (VaR Decomposition)", className="fw-bold text-muted mb-4 small"),
                            html.Div(id="right-var-contrib-container")
                        ], className="shadow-sm rounded bg-white p-4 h-100")
                    ], width=6),
                ], className="mb-5 g-4"),

                # Beta Tester vs Portfolio Row
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.H5("Beta Tester vs Portfolio", className="fw-bold text-muted mb-3 small"),
                            html.Div([
                                html.P("Calculate the historical Beta of any asset (even if not in your portfolio) against your portfolio returns over the selected risk window.", className="text-muted small mb-3"),
                                dbc.Row([
                                    dbc.Col([
                                        dbc.Input(
                                            id="beta-tester-ticker",
                                            placeholder="Enter Bloomberg Ticker (e.g. AAPL US Equity, MSFT US, SPX Index)...",
                                            type="text",
                                            className="shadow-sm"
                                        )
                                    ], width=8),
                                    dbc.Col([
                                        dbc.Button(
                                            "Calculate Beta",
                                            id="btn-calculate-beta",
                                            color="primary",
                                            className="shadow-sm w-100 fw-bold"
                                        )
                                    ], width=4)
                                ], className="g-2 mb-3"),
                                dcc.Loading(
                                    html.Div(id="beta-tester-result", className="mt-2"),
                                    type="circle"
                                )
                            ])
                        ], className="shadow-sm rounded bg-white p-4")
                    ], width=12)
                ], className="mb-5 g-4"),
                
                # Modal for VaR/CVaR calculations details
                dbc.Modal([
                    dbc.ModalHeader(dbc.ModalTitle(id="var-explanation-modal-title", className="fw-bold text-primary")),
                    dbc.ModalBody(id="var-explanation-modal-body"),
                ], id="var-explanation-modal", size="lg", is_open=False),
            ]),
            label="VaR", tab_id="tab-var", tabClassName="fw-bold"
        )

        tab_risk = dbc.Tab(
            html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.H5("Contribution to Risk (%)", className="fw-bold text-muted mb-3 small"),
                            dcc.Graph(id="risk-contribution-chart", style={"height": "380px"})
                        ], className="shadow-sm rounded bg-white p-4 h-100", style={"overflow": "visible"})
                    ], width=6),
                    
                    dbc.Col([
                        html.Div([
                            html.Div([
                                html.H5("Asset Return Volatility", className="fw-bold text-muted mb-0 small"),
                                dcc.Dropdown(
                                    id="risk-vol-period-selector",
                                    options=[
                                        {"label": "1 Month (1M)", "value": "1M"},
                                        {"label": "3 Months (3M)", "value": "3M"},
                                        {"label": "Entire Period (ITD)", "value": "ITD"}
                                    ],
                                    value="ITD",
                                    clearable=False,
                                    className="shadow-sm",
                                    style={"width": "180px", "position": "relative", "zIndex": "9999"}
                                )
                            ], className="d-flex justify-content-between align-items-center mb-3", style={"overflow": "visible"}),
                            dcc.Graph(id="asset-volatility-chart", style={"height": "380px"})
                        ], className="shadow-sm rounded bg-white p-4 h-100", style={"overflow": "visible"})
                    ], width=6),
                ], className="mb-5 mt-4 g-4", style={"overflow": "visible"}),

                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.H5("Worst Drawdowns & Asset Performance Detractors", className="fw-bold text-muted mb-4 small"),
                            html.Div(id="drawdown-contributors-container")
                        ], className="shadow-sm rounded bg-white p-4")
                    ], width=12)
                ], className="mb-5 g-4"),
                
                html.Div([
                    html.H5("Correlation Matrix", className="fw-bold text-muted mb-3 small"),
                    dcc.Graph(id="correlation-matrix", style={"height": "500px"})
                ], className="shadow-sm rounded bg-white p-4 mb-5"),
            ]),
            label="Risk", tab_id="tab-risk", tabClassName="fw-bold"
        )

        tab_data = dbc.Tab(
            html.Div([

                html.Div([
                    html.H5("Local Currency Prices (Before FX Conversion)", className="fw-bold text-muted mb-3 small"),
                    build_ag_grid(df_local_display, "")
                ], className="mb-5"),
                
                html.Div([
                    html.H5(f"Converted Prices ({base_ccy})", className="fw-bold text-muted mb-3 small"),
                    build_ag_grid(df_base_display, "")
                ], className="mb-5")
            ]),
            label="Data", tab_id="tab-data", tabClassName="fw-bold"
        )

        tabs = dbc.Tabs(
            [tab_perf, tab_attrib, tab_factors, tab_var, tab_risk, tab_data],
            id="backtest-tabs",
            active_tab="tab-perf",
            className="mb-3 border-bottom shadow-sm bg-white"
        )

        return html.Div([
            tabs,
            
            # Modal for historical correlation
            dbc.Modal([
                dbc.ModalHeader(dbc.ModalTitle(id="correl-modal-title")),
                dbc.ModalBody(id="correl-modal-body"),
                dbc.ModalFooter(dbc.Button("Close", id="correl-modal-close", className="ms-auto", n_clicks=0))
            ], id="correl-modal", size="xl", is_open=False),

            # Modal for Daily Spread Details
            dbc.Modal([
                dbc.ModalHeader(dbc.ModalTitle(id="spread-detail-modal-title", className="fw-bold")),
                dbc.ModalBody(id="spread-detail-modal-body"),
                dbc.ModalFooter(dbc.Button("Close", id="close-spread-detail-modal", className="ms-auto", n_clicks=0))
            ], id="spread-detail-modal", size="lg", is_open=False),
            
            # Modal for Contribution to Risk Details
            dbc.Modal([
                dbc.ModalHeader(dbc.ModalTitle(id="risk-contribution-modal-title", className="fw-bold text-primary")),
                dbc.ModalBody(id="risk-contribution-modal-body"),
                dbc.ModalFooter(dbc.Button("Close", id="close-risk-contribution-modal", className="ms-auto", n_clicks=0))
            ], id="risk-contribution-modal", size="lg", is_open=False)
            
        ], className="container-fluid p-0")

    except Exception as e:
        import traceback; traceback.print_exc()
        return html.Div(f"Error rendering dashboard: {e}", className="text-danger")

def _heatmap_pair_row(fig_p, fig_b, graph_id=None):
    p_kwargs = {"figure": fig_p, "style": {"height": "280px"}}
    b_kwargs = {"figure": fig_b, "style": {"height": "280px"}}
    if graph_id:
        p_kwargs["id"] = graph_id
        b_kwargs["id"] = f"{graph_id}-bench"

    return dbc.Row([
        dbc.Col([
            html.Label("Portfolio", className="small fw-bold text-muted mb-1"),
            dcc.Graph(**p_kwargs)
        ], width=6),
        dbc.Col([
            html.Label("Benchmark", className="small fw-bold text-muted mb-1"),
            dcc.Graph(**b_kwargs)
        ], width=6),
    ], className="g-3")

