"""
callbacks/backtest_drilldown.py
-------------------------------
Handles drill-down analysis for factor regression (click on bar chart).
Self-correcting: recalculates portfolio returns if missing from store.
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Input, Output, State, callback, no_update, html
import numpy as np
import dash


def clean_ticker(t):
    if not t:
        return ""
    t = str(t).strip().upper()
    for suffix in [" EQUITY", " INDEX", " CURNCY"]:
        if t.endswith(suffix):
            return t[:-len(suffix)].strip()
    return t


def normalize_factor_label(value):
    return str(value or "").strip().upper()


def factor_labels(factor):
    name = factor.get("name")
    num = clean_ticker(factor.get("ticker_num", ""))
    den = clean_ticker(factor.get("ticker_den", ""))
    raw_num = normalize_factor_label(factor.get("ticker_num", ""))
    raw_den = normalize_factor_label(factor.get("ticker_den", ""))

    labels = {normalize_factor_label(name), num, raw_num}
    if den and den != "1":
        labels.add(f"{num}/{den}")
    if raw_den and raw_den != "1":
        labels.add(f"{raw_num}/{raw_den}")
    return labels


@callback(
    [Output("factor-detail-modal", "is_open"),
     Output("factor-modal-title", "children"),
     Output("factor-detail-scatter", "figure")],
    [Input("portfolio-factor-bar-chart", "clickData"),
     Input("stock-factor-bar-chart", "clickData")],
    [State("factor-detail-modal", "is_open"),
     State("full-data-store", "data"),
     State("regression-target-selector", "value"),
     State("regression-window-selector", "value")],
    prevent_initial_call=True
)
def show_factor_detail_modal(portfolio_click, stock_click, is_open, store_data, selected_stock, window):
    ctx = dash.callback_context
    if not ctx.triggered or not store_data:
        return no_update, no_update, no_update

    triggered_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    # Identify which graph was clicked and get the clickData
    if triggered_id == "portfolio-factor-bar-chart":
        clickData = portfolio_click
        target_name = "Portfolio"
    elif triggered_id == "stock-factor-bar-chart":
        clickData = stock_click
        target_name = selected_stock
    else:
        return no_update, no_update, no_update

    if not clickData:
        return no_update, no_update, no_update

    try:
        factor_name = clickData['points'][0]['x']
        
        # 1. Extract data from store
        results = store_data.get('results', [])
        p_ret_data = store_data.get('portfolio_returns', [])
        meta = store_data.get('metadata', {})
        factor_data = meta.get('active_factors', [])
        valid_assets = meta.get('valid_assets', [])
        
        if not results:
            return True, "Error", px.scatter(title="Price data missing in store")

        # 2. Build Ticker prices DF
        df_prices = pd.DataFrame(results)
        df_prices['Date'] = pd.to_datetime(df_prices['Date']).dt.tz_localize(None)
        price_df = df_prices.drop_duplicates(subset=['Date', 'Ticker']).pivot(index='Date', columns='Ticker', values='Price')
        price_df = price_df.rename(columns=lambda x: clean_ticker(x))
        price_df = price_df.sort_index().ffill()
        
        # 3. Get Target returns
        if target_name == "Portfolio":
            if p_ret_data:
                p_ret_df = pd.DataFrame(p_ret_data)
                date_col = next((c for c in p_ret_df.columns if str(c).lower() in ['date', 'index']), None)
                if date_col is None:
                    date_col = p_ret_df.columns[0]
                p_ret_df[date_col] = pd.to_datetime(p_ret_df[date_col]).dt.tz_localize(None)
                ret_col = next((c for c in p_ret_df.columns if c != date_col), None)
                if ret_col is None:
                    return True, "Error", px.scatter(title="Portfolio returns series is incomplete")
                target_ret = p_ret_df.set_index(date_col)[ret_col]
            else:
                # Recalculate portfolio on the fly if missing (for legacy persistent data)
                if not valid_assets:
                    return True, "Error", px.scatter(title="Portfolio configuration (weights) missing for recalculation")
                
                # Simple weighted average of returns
                weights_map = {clean_ticker(a['ticker']): float(a['weight']) for a in valid_assets}
                total_w = sum(weights_map.values()) or 1
                
                port_val = pd.Series(0.0, index=price_df.index)
                for t, w in weights_map.items():
                    if t in price_df.columns:
                        s = price_df[t]
                        first = s.first_valid_index()
                        if first:
                            rebased = (s / s.loc[first]) * 100
                            port_val += rebased.fillna(0) * (w / total_w)
                
                target_ret = port_val.pct_change().dropna()
        else:
            clean_target = clean_ticker(target_name)
            if clean_target not in price_df.columns:
                return True, "Missing Stock", px.scatter(title=f"Price data for stock {target_name} ({clean_target}) missing")
            
            target_ret = price_df[clean_target].pct_change().dropna()

        # 4. Find Factor components
        clicked_label = normalize_factor_label(factor_name)
        f_info = next((f for f in factor_data if clicked_label in factor_labels(f)), None)

        if not f_info:
            return True, "Factor Not Found", px.scatter(title=f"Could not find configuration for {factor_name}")

        num, den = clean_ticker(f_info.get('ticker_num', '')), clean_ticker(f_info.get('ticker_den', ''))
        if num not in price_df.columns:
            return True, "Missing Prices", px.scatter(title=f"Price data for {num} missing")
        
        if den and den != '1' and den not in price_df.columns:
             return True, "Missing Prices", px.scatter(title=f"Price data for {den} missing")

        # 5. Calculate Factor Returns
        if den == '1' or not den:
            f_ret = price_df[num].pct_change().dropna() * 100
        else:
            ratio = price_df[num] / price_df[den]
            f_ret = ratio.pct_change().dropna() * 100
        
        # 6. Align and Scatter
        # Ensure target_ret is in %
        target_ret_pct = target_ret * 100 if target_ret.abs().max() < 1 else target_ret
        
        combined = pd.concat([target_ret_pct, f_ret], axis=1).dropna()
        combined.columns = ['Target', 'Factor']
        
        # Apply Window Filter to match selected regression window
        if not combined.empty:
            last_date = combined.index.max()
            if window == "3M":
                start_offset = last_date - pd.DateOffset(months=3)
            elif window == "1M":
                start_offset = last_date - pd.DateOffset(months=1)
            else:
                start_offset = combined.index.min()
            combined = combined[combined.index >= start_offset]

        if combined.empty:
            return True, "No Overlap", px.scatter(title=f"No overlapping dates between {target_name} and Factor for window {window}")
        
        fig = px.scatter(
            combined, x='Factor', y='Target',
            title=f"Correlation Analysis: {target_name} vs {factor_name} ({window})",
            labels={'Factor': f"{factor_name} Returns (%)", 'Target': f"{target_name} Returns (%)"},
            template="plotly_white",
            opacity=0.6,
            trendline="ols",
            trendline_color_override="red"
        )
        
        fig.update_layout(font_family="Inter", margin=dict(t=80, b=40, l=40, r=40))
        
        return True, f"Factor Detail: {factor_name}", fig

    except Exception as e:
        import traceback
        print(traceback.format_exc())
        return True, "System Error", px.scatter(title=f"Error: {str(e)}")
