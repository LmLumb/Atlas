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
# ─── Callback: Correlation Matrix Click ─────────────────────────────────────

@callback(
    [Output("correl-modal", "is_open"),
     Output("correl-modal-title", "children"),
     Output("correl-modal-body", "children")],
    [Input("correlation-matrix", "clickData"),
     Input("correl-modal-close", "n_clicks")],
    [State("full-data-store", "data"),
     State("correl-modal", "is_open"),
     State("risk-vol-period-selector", "value")],
    prevent_initial_call=True
)
def handle_correlation_click(click_data, close_clicks, store_data, is_open, period):
    ctx = dash.callback_context
    if not ctx.triggered:
        return no_update, no_update, no_update
        
    triggered_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    if triggered_id == "correl-modal-close":
        return False, no_update, no_update
        
    if triggered_id == "correlation-matrix" and click_data:
        try:
            point = click_data['points'][0]
            ticker1 = point['x']
            ticker2 = point['y']
            
            if ticker1 == ticker2:
                return no_update, no_update, no_update # No point in showing self-correlation
                
            results = store_data.get('results')
            meta = store_data.get('metadata', {})
            if not results:
                return True, "Error", "No data found in store."
                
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
            
            # Apply FX Conversions to match weights page risk metrics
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

            if ticker1 not in price_df.columns or ticker2 not in price_df.columns:
                return True, "Error", f"Data not found for {ticker1} or {ticker2}."
                
            ret1 = price_df[ticker1].pct_change().dropna()
            ret2 = price_df[ticker2].pct_change().dropna()
            
            merged = pd.DataFrame({'ret1': ret1, 'ret2': ret2}).dropna()
            
            if len(merged) < 30:
                return True, "Error", "Not enough data to calculate rolling correlation."
                
            rolling_corr = merged['ret1'].rolling(window=30).corr(merged['ret2']).dropna()
            
            # Filter rolling correlation series by the selected period
            if period and not rolling_corr.empty:
                last_date = rolling_corr.index.max()
                if period == "3M":
                    start_offset = last_date - pd.DateOffset(months=3)
                elif period == "1M":
                    start_offset = last_date - pd.DateOffset(months=1)
                else:
                    start_offset = rolling_corr.index.min()
                rolling_corr = rolling_corr[rolling_corr.index >= start_offset]

            if rolling_corr.empty:
                return True, "No Overlap", f"No correlation data in the selected period ({period})"

            fig = go.Figure()
            fig.add_trace(go.Scatter(x=rolling_corr.index, y=rolling_corr.values, mode='lines', name='30D Rolling Correl', line=dict(color='black', width=2)))
            
            fig.update_layout(
                xaxis_title="Date",
                yaxis_title="Correlation",
                yaxis=dict(range=[-1.1, 1.1]),
                template="plotly_white",
                height=400,
                margin=dict(l=40, r=40, t=20, b=40)
            )
            
            return True, f"Historical Correlation (30D Rolling): {ticker1} vs {ticker2} ({period if period else 'ITD'})", dcc.Graph(figure=fig)
            
        except Exception as e:
            import traceback; traceback.print_exc()
            return True, "Error", f"Failed to calculate correlation: {e}"
            
    return is_open, no_update, no_update



@callback(
    [Output("portfolio-bench-regression-container", "children"),
     Output("portfolio-factor-regression-container", "children"),
     Output("stock-bench-regression-container", "children"),
     Output("stock-factor-regression-container", "children")],
    [Input("regression-window-selector", "value"),
     Input("regression-target-selector", "value")],
    [State("full-data-store", "data")]
)
def update_regression_results(window, target, store_data):
    err_div = html.Div("No data loaded.", className="text-muted")
    if not store_data:
        return err_div, err_div, err_div, err_div
        
    results = store_data.get('results')
    meta = store_data.get('metadata')
    
    if not results or not meta:
        return err_div, err_div, err_div, err_div
        
    try:
        # Reconstruct price_df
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
        up_bench = clean_ticker(meta.get('bench_ticker', 'SPX INDEX'))
        bench_ccy = meta.get('bench_ccy', 'USD')
        valid_assets = meta.get('valid_assets', [])
        
        # Run FX conversions
        from analysis import get_fx_mappings
        fx_map = get_fx_mappings()
        
        for asset in valid_assets:
            a_ticker = clean_ticker(asset['ticker'])
            if asset['currency'] != base_ccy:
                fx = clean_ticker(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
                if a_ticker in price_df.columns and fx in price_df.columns:
                    price_df[a_ticker] = price_df[a_ticker] * price_df[fx]
                    
        if up_bench and bench_ccy != base_ccy:
            fx = clean_ticker(fx_map.get(bench_ccy, f"{bench_ccy}{base_ccy} CURNCY"))
            if up_bench in price_df.columns and fx in price_df.columns:
                price_df[up_bench] = price_df[up_bench] * price_df[fx]
                
        weights_map = {clean_ticker(a['ticker']): float(a['weight']) for a in valid_assets}
        total_weight = sum(weights_map.values()) or 1
        
        # Reconstruct portfolio_val
        is_dynamic = meta.get('is_dynamic', False)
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
                else:
                    portfolio_val = pd.Series(100.0, index=price_df.index)
            except:
                portfolio_val = pd.Series(100.0, index=price_df.index)
            finally:
                conn.close()
        else:
            # Static
            rebased_df = pd.DataFrame(index=price_df.index)
            for ticker in price_df.columns:
                series = price_df[ticker]
                first_valid = series.first_valid_index()
                if first_valid is not None:
                    base_price = series.loc[first_valid]
                    rebased_df[ticker] = (series / base_price) * 100 if base_price != 0 else 0
                    
            portfolio_val = pd.Series(0.0, index=price_df.index, dtype=float)
            for ticker, weight in weights_map.items():
                if ticker in rebased_df.columns:
                    portfolio_val += rebased_df[ticker].fillna(0) * (weight / total_weight)
                    
        daily_p_ret = portfolio_val.pct_change().dropna()
        daily_b_ret = price_df[up_bench].pct_change().dropna() if up_bench and up_bench in price_df.columns else None
        
        # 1. Target Series
        daily_p_target = daily_p_ret
        
        target_clean = clean_ticker(target)
        daily_s_target = price_df[target_clean].pct_change().dropna() if target_clean and target_clean in price_df.columns else None
            
        # 2. Reconstruct Factors
        factor_returns_df = pd.DataFrame(index=daily_p_ret.index)
        for f in meta.get('active_factors', []):
            num, den = clean_ticker(f.get('ticker_num', '')), clean_ticker(f.get('ticker_den', ''))
            if num in price_df.columns:
                if den == '1' or not den:
                    factor_returns_df[f.get('name', num)] = price_df[num].pct_change().dropna() * 100
                elif den in price_df.columns:
                    factor_returns_df[f.get('name', f"{num}/{den}")] = (price_df[num] / price_df[den]).pct_change().dropna() * 100
                    
        # 3. Apply Window Filter
        last_date = daily_p_target.index.max()
        if window == "3M":
            start_offset = last_date - pd.DateOffset(months=3)
        elif window == "1M":
            start_offset = last_date - pd.DateOffset(months=1)
        else:
            start_offset = daily_p_target.index.min()
            
        factor_returns_df_filtered = factor_returns_df[factor_returns_df.index >= start_offset]
        b_ret_for_reg = None
        if daily_b_ret is not None:
            daily_b_ret_filtered = daily_b_ret[daily_b_ret.index >= start_offset]
            b_ret_for_reg = daily_b_ret_filtered * 100
            
        # Regressions for Portfolio
        p_ret_filtered = daily_p_target[daily_p_target.index >= start_offset] * 100
        p_factor_reg = run_factor_regression(p_ret_filtered, factor_returns_df_filtered, b_ret_for_reg, up_bench, target_name="Portfolio", graph_id="portfolio-factor-bar-chart")
        p_bench_reg = run_benchmark_regression(p_ret_filtered, b_ret_for_reg, up_bench, target_name="Portfolio")
        if p_bench_reg is None:
            p_bench_reg = html.Div("No benchmark.", className="text-muted")
            
        # Regressions for Stock
        s_factor_reg = html.Div("Select a valid stock target.", className="text-muted")
        s_bench_reg = html.Div("Select a valid stock target.", className="text-muted")
        
        if daily_s_target is not None:
            s_ret_filtered = daily_s_target[daily_s_target.index >= start_offset] * 100
            s_factor_reg = run_factor_regression(s_ret_filtered, factor_returns_df_filtered, b_ret_for_reg, up_bench, target_name=target, graph_id="stock-factor-bar-chart")
            s_bench_reg = run_benchmark_regression(s_ret_filtered, b_ret_for_reg, up_bench, target_name=target)
            if s_bench_reg is None:
                s_bench_reg = html.Div("No benchmark.", className="text-muted")
        
        return p_bench_reg, p_factor_reg, s_bench_reg, s_factor_reg
        
    except Exception as e:
        import traceback; traceback.print_exc()
        err = html.Div(f"Error: {e}", className="text-danger")
        return err, err, err, err

