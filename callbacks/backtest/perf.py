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
# ─── Callback: Daily Spread Bar Click ────────────────────────────────────────

@callback(
    [Output("spread-detail-modal", "is_open"),
     Output("spread-detail-modal-title", "children"),
     Output("spread-detail-modal-body", "children")],
    [Input("daily-spread-graph", "clickData"),
     Input("close-spread-detail-modal", "n_clicks")],
    [State("spread-detail-modal", "is_open"),
     State("full-data-store", "data"),
     State("basket-selector", "value")]
)
def handle_spread_bar_click(click_data, close_clicks, is_open, store_data, basket_id):
    ctx = dash.callback_context
    if not ctx.triggered:
        return False, "", ""
        
    trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
    
    if trigger_id == "close-spread-detail-modal":
        return False, "", ""
        
    if trigger_id == "daily-spread-graph" and click_data:
        try:
            point = click_data["points"][0]
            clicked_date_str = point["x"]
            if " " in clicked_date_str:
                clicked_date_str = clicked_date_str.split(" ")[0]
            clicked_date = pd.to_datetime(clicked_date_str)
            
            if not store_data or 'results' not in store_data:
                return True, "No Data", "No backtest data loaded."
                
            results = store_data['results']
            meta = store_data.get('metadata', {})
            
            def clean_ticker(t):
                if not t: return ""
                t = str(t).strip().upper()
                for suffix in [" EQUITY", " INDEX", " CURNCY"]:
                    if t.endswith(suffix):
                        return t[:-len(suffix)].strip()
                return t
                
            # Reconstruct price_df
            df = pd.DataFrame(results)
            df['Date'] = pd.to_datetime(df['Date'])
            price_df = df.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
            price_df = price_df.rename(columns=lambda x: clean_ticker(x))
            
            if not price_df.empty:
                all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='B')
                price_df = price_df.reindex(all_days).ffill()
            
            # Base Currency Conversions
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
            asset_returns = price_df[asset_tickers].pct_change()
            
            # Fetch Dynamic/Static Weights
            basket_id_resolved = None
            if basket_id:
                try: basket_id_resolved = int(basket_id)
                except: pass
            if not basket_id_resolved:
                basket_id_resolved = meta.get('basket_id')
                
            is_dynamic = False
            if basket_id_resolved:
                from analysis import _get_connection
                conn = _get_connection()
                try:
                    res = conn.execute("SELECT is_dynamic FROM baskets WHERE id = ?", (basket_id_resolved,)).fetchone()
                    if res and res[0]: is_dynamic = True
                except: pass
                finally: conn.close()
                
            weights_map = {}
            if is_dynamic and basket_id_resolved:
                from analysis import _get_connection
                conn = _get_connection()
                try:
                    weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ? AND date = ?", 
                                             conn, params=(basket_id_resolved, clicked_date_str))
                    if weights_df.empty:
                        cursor = conn.cursor()
                        cursor.execute("SELECT MAX(date) FROM dynamic_basket_weights WHERE basket_id = ? AND date <= ?", (basket_id_resolved, clicked_date_str))
                        row_date = cursor.fetchone()
                        if row_date and row_date[0]:
                            weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ? AND date = ?", 
                                                     conn, params=(basket_id_resolved, row_date[0]))
                    
                    for _, r in weights_df.iterrows():
                        weights_map[clean_ticker(r['ticker'])] = float(r['weight'])
                except: pass
                finally: conn.close()
            else:
                weights_map = {a['ticker']: float(a['weight']) for a in valid_assets}
                
            total_weight = sum(weights_map.values()) or 1
            weights_map_norm = {k: v / total_weight for k, v in weights_map.items()}
            
            if clicked_date not in asset_returns.index:
                return True, f"Details for {clicked_date_str}", "No returns data found for this specific date."
                
            day_returns = asset_returns.loc[clicked_date]
            
            # Fetch RPL
            rpl_val = None
            rpl_series = None
            if basket_id_resolved:
                from analysis import get_dynamic_prices
                rpl_df = get_dynamic_prices(basket_id_resolved)
                if rpl_df is not None and not rpl_df.empty:
                    rpl_df['date'] = pd.to_datetime(rpl_df['date'])
                    rpl_df = rpl_df.set_index('date').sort_index()
                    rpl_series = rpl_df['price']
                    
            rpl_day_return = None
            if rpl_series is not None:
                rpl_pct = rpl_series.pct_change().dropna()
                if clicked_date in rpl_pct.index:
                    rpl_day_return = rpl_pct.loc[clicked_date]
                    
            # Calculate backtested portfolio return for that day
            portfolio_day_return = None
            if is_dynamic:
                from analysis import _get_connection
                conn = _get_connection()
                try:
                    cursor = conn.cursor()
                    cursor.execute("SELECT MAX(date) FROM dynamic_basket_weights WHERE basket_id = ? AND date < ?", (basket_id_resolved, clicked_date_str))
                    row_date = cursor.fetchone()
                    if row_date and row_date[0]:
                        prev_weights_df = pd.read_sql("SELECT ticker, weight FROM dynamic_basket_weights WHERE basket_id = ? AND date = ?", 
                                                     conn, params=(basket_id_resolved, row_date[0]))
                        if not prev_weights_df.empty:
                            prev_weights_map = {clean_ticker(r['ticker']): float(r['weight']) for _, r in prev_weights_df.iterrows()}
                            prev_total = sum(prev_weights_map.values()) or 1
                            prev_weights_map_norm = {k: v / prev_total for k, v in prev_weights_map.items()}
                            
                            portfolio_day_return = sum(day_returns.get(t, 0) * prev_weights_map_norm.get(t, 0) for t in prev_weights_map_norm)
                except: pass
                finally: conn.close()
                
            if portfolio_day_return is None:
                portfolio_day_return = sum(day_returns.get(t, 0) * weights_map_norm.get(t, 0) for t in weights_map_norm)
                
            if rpl_day_return is None:
                rpl_day_return = 0.0
                
            spread = (portfolio_day_return - rpl_day_return) * 100
            
            # Format UI summary
            summary_cards = dbc.Row([
                dbc.Col(html.Div([
                    html.Label("PORTFOLIO RETURN", className="text-muted small fw-bold d-block"),
                    html.Div(f"{portfolio_day_return*100:+.3f}%", className="fs-5 fw-bold " + ("text-success" if portfolio_day_return >= 0 else "text-danger"))
                ], className="p-3 bg-light rounded text-center border shadow-sm"), width=4),
                dbc.Col(html.Div([
                    html.Label("ISIN RPL RETURN", className="text-muted small fw-bold d-block"),
                    html.Div(f"{rpl_day_return*100:+.3f}%", className="fs-5 fw-bold " + ("text-success" if rpl_day_return >= 0 else "text-danger"))
                ], className="p-3 bg-light rounded text-center border shadow-sm"), width=4),
                dbc.Col(html.Div([
                    html.Label("OUTPERFORMANCE SPREAD", className="text-muted small fw-bold d-block"),
                    html.Div(f"{spread:+.3f}%", className="fs-5 fw-bold " + ("text-success" if spread >= 0 else "text-danger"))
                ], className="p-3 bg-light rounded text-center border shadow-sm"), width=4),
            ], className="g-3 mb-4")
            
            # Horizontal Bar Chart for constituents
            const_data = []
            for t in asset_tickers:
                ret = day_returns.get(t, 0) * 100
                w = weights_map_norm.get(t, 0) * 100
                const_data.append({
                    'Ticker': t,
                    'Return': ret,
                    'Weight': w,
                    'Label': f"{t} ({w:.1f}%)"
                })
            
            df_const = pd.DataFrame(const_data).sort_values('Return', ascending=True)
            
            colors = ['#10b981' if val >= 0 else '#ef4444' for val in df_const['Return']]
            
            fig = go.Figure(go.Bar(
                y=df_const['Label'],
                x=df_const['Return'],
                orientation='h',
                marker=dict(color=colors, line=dict(width=0)),
                hovertemplate="<b>%{y}</b><br>Daily Return: %{x:+.3f}%<extra></extra>"
            ))
            
            fig.update_layout(
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                title=dict(
                    text="Constituent Daily Returns (%)",
                    font=dict(family="Inter", size=13, color="#475569", weight="bold"),
                ),
                margin=dict(l=150, r=40, t=40, b=20),
                xaxis=dict(showgrid=True, gridcolor="#f1f5f9", title="Return (%)", zeroline=True, zerolinecolor="#cbd5e1"),
                yaxis=dict(showgrid=False, title=None),
                height=max(200, len(asset_tickers) * 25),
                font=dict(family="Inter", size=10)
            )
            
            modal_content = html.Div([
                summary_cards,
                dcc.Graph(figure=fig, style={"width": "100%"})
            ])
            
            return True, f"Details for {clicked_date_str}", modal_content
            
        except Exception as e:
            import traceback
            print(traceback.format_exc())
            return True, "Error", f"An error occurred while loading details: {e}"
            
    return False, "", ""


def _build_portfolio_kpi(label: str, value: str, color_class: str = ""):
    return dbc.Col(dbc.Card([
        dbc.CardBody([
            html.H6(label, className="text-muted small mb-2", style={"letterSpacing": "1px", "fontWeight": "600"}),
            html.H2(value, className=f"{color_class} mb-0", style={"fontWeight": "800"}),
        ])
    ], className="border-0 shadow-sm h-100"), className="col")


def get_window_dates(df_index, window: str):
    if df_index.empty:
        return None, None
        
    last_date = df_index.max()
    
    if window == "1D":
        unique_dates = sorted(df_index)
        if len(unique_dates) >= 2:
            start_date = unique_dates[-2]
        else:
            start_date = unique_dates[0]
    elif window == "WTD":
        # Start of the week (Monday)
        start_date = last_date - pd.Timedelta(days=last_date.dayofweek)
    elif window == "MTD":
        # Start of the month
        start_date = pd.to_datetime(datetime(last_date.year, last_date.month, 1))
    elif window == "YTD":
        # Start of the year
        start_date = pd.to_datetime(datetime(last_date.year, 1, 1))
    else: # ITD
        start_date = df_index.min()
        
    # Localize or normalize timezone
    if hasattr(last_date, 'tz') and last_date.tz is not None:
        start_date = pd.to_datetime(start_date).tz_localize(last_date.tz)
    else:
        start_date = pd.to_datetime(start_date).tz_localize(None)
        
    # Adjust start_date to the last business day prior to the period to base at 100 correctly
    if window in ["WTD", "MTD", "YTD"]:
        prior_dates = df_index[df_index < start_date]
        if not prior_dates.empty:
            start_date = prior_dates.max()
            
    start_date = max(start_date, df_index.min())
    return start_date, last_date


@callback(
    [Output("portfolio-kpis-container", "children"),
     Output("perf-graph-container", "children"),
     Output("perf-bar-chart-container", "children"),
     Output("drawdown-graph-container", "children"),
     Output("volatility-graph-container", "children"),
     Output("drawdown-contributors-container", "children")],
    [Input("perf-window-selector", "value"),
     Input("full-data-store", "data"),
     Input("basket-selector", "value")],
    prevent_initial_call=False
)
def update_perf_window(selected_window, store_data, basket_id):
    if not store_data or 'results' not in store_data:
        return no_update, no_update, no_update, no_update, no_update, no_update

    try:
        results = store_data.get('results')
        meta = store_data.get('metadata')
        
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

        # Apply date window filtering
        start_date, end_date = get_window_dates(price_df.index, selected_window)
        price_df = price_df.loc[start_date:end_date]
        
        if price_df.empty or len(price_df) < 2:
            return html.Div("Not enough data in selected window."), go.Figure(), go.Figure(), go.Figure(), go.Figure(), html.Div()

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
        
        for trace in fig_performance.data:
            if trace.name not in ["PORTFOLIO", "ISIN RPL (NAV)"] and not trace.name.startswith("BENCH"):
                trace.showlegend = False
                
        fig_drawdown, max_dd = build_drawdown_chart(portfolio_val, bench_val)
        fig_volatility, avg_vol, sharpe = build_volatility_chart(daily_p_ret, daily_b_ret)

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

        kpis_row = dbc.Row(portfolio_kpis, className="g-3 mb-4 mt-3")
        
        perf_graph_widget = dcc.Graph(id="perf-graph", figure=fig_performance, style={"height": "480px"})
        perf_bar_widget = dcc.Graph(
            id="perf-bar-chart",
            figure=fig_bar,
            config={'displayModeBar': False},
            style={"height": "460px"}
        )
        drawdown_graph_widget = dcc.Graph(id="drawdown-graph", figure=fig_drawdown, style={"height": "400px"})
        volatility_graph_widget = dcc.Graph(id="volatility-graph", figure=fig_volatility, style={"height": "400px"})

        # Calculate worst drawdown contributors dynamically
        drawdown_contributors_widget = _calculate_drawdown_contributors(
            portfolio_val, price_df, weights_map, is_dynamic, basket_id_resolved
        )

        return kpis_row, perf_graph_widget, perf_bar_widget, drawdown_graph_widget, volatility_graph_widget, drawdown_contributors_widget

    except Exception as e:
        import traceback
        traceback.print_exc()
        return no_update, no_update, no_update, no_update, no_update, no_update


def _calculate_drawdown_contributors(portfolio_val, price_df, weights_map, is_dynamic, basket_id):
    try:
        # 1. Compute drawdown series
        rolling_max = portfolio_val.cummax()
        dd = (portfolio_val / rolling_max - 1) * 100
        
        # 2. Find non-overlapping drawdown periods
        events = []
        i = 0
        n = len(dd)
        dates = dd.index
        
        while i < n:
            if dd.iloc[i] < 0:
                peak_idx = max(0, i - 1)
                p_date = dates[peak_idx]
                
                trough_idx = i
                min_dd = dd.iloc[i]
                
                j = i
                while j < n and dd.iloc[j] < 0:
                    if dd.iloc[j] < min_dd:
                        min_dd = dd.iloc[j]
                        trough_idx = j
                    j += 1
                    
                t_date = dates[trough_idx]
                r_date = dates[j] if j < n else None
                
                events.append({
                    'peak_date': p_date,
                    'trough_date': t_date,
                    'recovery_date': r_date,
                    'max_dd': min_dd
                })
                i = j
            else:
                i += 1
                
        # Take top 3 worst drawdowns
        events = sorted(events, key=lambda x: x['max_dd'])[:3]
        
        if not events:
            return html.Div("No drawdowns registered over the selected period.", className="text-muted text-center py-4")
            
        # Fetch weights history if dynamic
        weights_df = None
        if is_dynamic and basket_id:
            from analysis import _get_connection
            conn = _get_connection()
            try:
                weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ?", conn, params=(basket_id,))
                weights_df['date'] = pd.to_datetime(weights_df['date'])
            except Exception:
                pass
            finally:
                conn.close()
                
        cards = []
        for rank, ev in enumerate(events):
            p_dt = ev['peak_date']
            t_dt = ev['trough_date']
            r_dt = ev['recovery_date']
            
            contribs = []
            
            # Fetch active weights
            active_weights = {}
            if weights_df is not None and not weights_df.empty:
                w_sub = weights_df[weights_df['date'] <= p_dt]
                if not w_sub.empty:
                    max_w_dt = w_sub['date'].max()
                    w_at_peak = w_sub[w_sub['date'] == max_w_dt]
                    for _, row in w_at_peak.iterrows():
                        active_weights[row['ticker']] = float(row['weight'])
            
            if not active_weights:
                active_weights = {t: float(w) for t, w in weights_map.items()}
                
            total_w = sum(active_weights.values()) or 1.0
            
            for ticker, w in active_weights.items():
                if ticker in price_df.columns:
                    p_series = price_df[ticker]
                    p_peak_idx = p_series.index[p_series.index <= p_dt]
                    p_trough_idx = p_series.index[p_series.index <= t_dt]
                    
                    if not p_peak_idx.empty and not p_trough_idx.empty:
                        val_peak = p_series.loc[p_peak_idx[-1]]
                        val_trough = p_series.loc[p_trough_idx[-1]]
                        
                        if val_peak > 0:
                            ret = (val_trough / val_peak) - 1.0
                            contrib = (w / total_w) * ret * 100
                            contribs.append({
                                'ticker': ticker,
                                'weight': (w / total_w) * 100,
                                'return': ret * 100,
                                'contribution': contrib
                            })
                            
            # Sort worst detractors first
            contribs = sorted(contribs, key=lambda x: x['contribution'])
            
            table_rows = []
            for c in contribs:
                color_class = "text-danger fw-bold" if c['contribution'] < 0 else "text-success fw-bold"
                table_rows.append(html.Tr([
                    html.Td(c['ticker'], className="fw-semibold text-start py-1"),
                    html.Td(f"{c['weight']:.1f}%", className="text-end text-muted py-1"),
                    html.Td(f"{c['return']:+.1f}%", className="text-end text-muted py-1"),
                    html.Td(f"{c['contribution']:+.2f}%", className=f"text-end py-1 {color_class}")
                ]))
                
            recovery_str = r_dt.strftime('%Y-%m-%d') if r_dt is not None else 'Not yet recovered'
            card_el = dbc.Col([
                dbc.Card([
                    dbc.CardHeader([
                        html.Div([
                            html.Span(f"Rank #{rank + 1} Drawdown", className="badge bg-danger-subtle text-danger fw-bold px-2 py-1 rounded-pill small"),
                            html.H4(f"{ev['max_dd']:.2f}%", className="text-danger fw-extrabold mb-0 mt-2")
                        ], className="d-flex flex-column align-items-start"),
                    ], className="border-0 bg-transparent pt-3 px-3 pb-0"),
                    dbc.CardBody([
                        html.Div([
                            html.Div([
                                html.Span("Peak Date:", className="text-muted small me-1"),
                                html.Span(p_dt.strftime('%Y-%m-%d'), className="fw-bold small text-dark")
                            ], className="mb-1"),
                            html.Div([
                                html.Span("Trough Date:", className="text-muted small me-1"),
                                html.Span(t_dt.strftime('%Y-%m-%d'), className="fw-bold small text-dark")
                            ], className="mb-1"),
                            html.Div([
                                html.Span("Recovery Date:", className="text-muted small me-1"),
                                html.Span(recovery_str, className="fw-bold small text-dark")
                            ], className="mb-3")
                        ], className="border-bottom pb-2 mb-3"),
                        
                        html.H6("Asset Performance Impact", className="text-muted small fw-bold mb-2", style={"fontSize": "11px", "letterSpacing": "0.5px"}),
                        html.Table([
                            html.Thead([
                                html.Tr([
                                    html.Th("Asset", className="text-start py-1 text-muted small", style={"fontSize": "10px"}),
                                    html.Th("Weight", className="text-end py-1 text-muted small", style={"fontSize": "10px"}),
                                    html.Th("Return", className="text-end py-1 text-muted small", style={"fontSize": "10px"}),
                                    html.Th("Contrib", className="text-end py-1 text-muted small", style={"fontSize": "10px"})
                                ])
                            ], className="border-bottom"),
                            html.Tbody(table_rows)
                        ], className="table table-sm table-borderless mb-0")
                    ], className="p-3")
                ], className="border-0 shadow-sm h-100 hover-lift")
            ], className="col-md-4")
            
            cards.append(card_el)
            
        return dbc.Row(cards, className="g-3")
        
    except Exception as ex:
        import traceback
        traceback.print_exc()
        return html.Div(f"Error calculating drawdown contributors: {ex}", className="text-danger p-3")

