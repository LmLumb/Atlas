"""
callbacks/backtest/weights.py
-----------------------------
Dynamic Volatility, Correlation Matrix, and Risk Contribution Calculator.
Calculates stock volatilities, correlation matrices, and contribution to risk
based on chosen rolling period (1M, 3M, ITD).
"""

import dash
from dash import html, dcc, Input, Output, State, callback, no_update
import dash_bootstrap_components as dbc
import pandas as pd
import numpy as np
import plotly.graph_objects as go

from charts.correlation import build_static_correlation_matrix
from charts.risk_contribution import build_risk_contribution_chart

@callback(
    [Output("asset-volatility-chart", "figure"),
     Output("correlation-matrix", "figure"),
     Output("risk-contribution-chart", "figure")],
    [Input("risk-vol-period-selector", "value"),
     Input("full-data-store", "data")]
)
def update_dynamic_risk_charts(period, store_data):
    if not store_data:
        return go.Figure(), go.Figure(), go.Figure()
        
    results = store_data.get('results')
    meta = store_data.get('metadata')
    
    if not results or not meta:
        return go.Figure(), go.Figure(), go.Figure()
        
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
        valid_assets = meta.get('valid_assets', [])
        
        # FX Conversion to base currency
        from analysis import get_fx_mappings
        fx_map = get_fx_mappings()
        
        for asset in valid_assets:
            a_ticker = clean_ticker(asset['ticker'])
            if asset['currency'] != base_ccy:
                fx = clean_ticker(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
                if a_ticker in price_df.columns and fx in price_df.columns:
                    price_df[a_ticker] = price_df[a_ticker] * price_df[fx]
                    
        weights_map = {clean_ticker(a['ticker']): float(a['weight']) for a in valid_assets}
        total_weight = sum(weights_map.values()) or 1
        
        # Reconstruct portfolio_val and dynamic weights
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
                
        # Filter prices by chosen period (1M, 3M, ITD)
        last_date = price_df.index.max()
        if period == "3M":
            start_offset = last_date - pd.DateOffset(months=3)
        elif period == "1M":
            start_offset = last_date - pd.DateOffset(months=1)
        else:
            start_offset = price_df.index.min()
            
        price_df_filtered = price_df[price_df.index >= start_offset]
        
        # Calculate daily returns over filtered period
        asset_returns = price_df_filtered.pct_change().dropna(how='all')
        
        tickers = [clean_ticker(a['ticker']) for a in valid_assets]
        tickers = [t for t in tickers if t in asset_returns.columns]
        
        # 1. Calculate Stock Volatilities
        vols = {}
        for t in tickers:
            std = asset_returns[t].std()
            vols[t] = std * np.sqrt(252) * 100 if not np.isnan(std) else 0.0
            
        # Sort volatilities by portfolio weight
        clean_weights_map = {clean_ticker(k): float(v) for k, v in weights_map.items()}
        sorted_tickers = sorted(vols.keys(), key=lambda x: clean_weights_map.get(x, 0.0))
        vols_df = pd.DataFrame([
            {"ticker": t, "volatility": vols[t]} for t in sorted_tickers
        ])
        
        fig_vol = go.Figure(go.Bar(
            x=vols_df['volatility'],
            y=vols_df['ticker'],
            orientation='h',
            marker=dict(
                color='#6366f1',
                line=dict(width=0),
                cornerradius=4
            ),
            text=[f"{v:.1f}%" for v in vols_df['volatility']],
            textposition='outside',
            hovertemplate="<b>%{y}</b><br>Volatility: %{x:.2f}%<extra></extra>"
        ))
        fig_vol.update_layout(
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=40, t=10, b=10),
            xaxis=dict(showgrid=True, gridcolor="#f1f5f9", zeroline=True, zerolinecolor="#cbd5e1", title="Annual Volatility (%)"),
            yaxis=dict(showgrid=False),
            height=380,
            font=dict(family="Inter", size=11)
        )
        
        # 2. Calculate Correlation Matrix
        corr_df = asset_returns[tickers].corr()
        if corr_df.empty or corr_df.isnull().all().all():
            fig_corr = go.Figure()
        else:
            # Calculate average correlation for each column, excluding self-correlation (1.0)
            avg_corrs = []
            for col in corr_df.columns:
                other_corrs = corr_df.loc[corr_df.index != col, col].dropna()
                if not other_corrs.empty:
                    avg_corrs.append(other_corrs.mean())
                else:
                    avg_corrs.append(0.0) # Default if only 1 asset
            
            # Calculate dynamic min and max boundaries for the Average correlation row
            avg_min = min(avg_corrs) if avg_corrs else 0.0
            avg_max = max(avg_corrs) if avg_corrs else 1.0
            if avg_min == avg_max:
                avg_min -= 0.05
                avg_max += 0.05
                
            from plotly.subplots import make_subplots
            
            # Create a 2-row subplot (Row 1: Matrix, Row 2: Average Row)
            # We set shared_xaxes=False to allow tick labels (stock names) to display under Row 1
            # We increase vertical_spacing to 0.08 to make perfect room for these tick labels
            fig_corr = make_subplots(
                rows=2, cols=1,
                shared_xaxes=False,
                vertical_spacing=0.08, 
                row_heights=[0.90, 0.10]
            )
            
            # Row 1: Correlation Matrix (RdBu_r) - smooth solid cells
            fig_corr.add_trace(
                go.Heatmap(
                    z=corr_df.values,
                    x=corr_df.columns,
                    y=corr_df.index,
                    colorscale='RdBu_r',
                    zmin=-1,
                    zmax=1,
                    text=np.round(corr_df.values, 2),
                    texttemplate="%{text}",
                    showscale=False,
                    hoverongaps=False,
                    hovertemplate="<b>%{x} vs %{y}</b><br>Correlation: %{z:.2f}<extra></extra>"
                ),
                row=1, col=1
            )
            
            # Row 2: Average Correlation (Green-to-Red colorscale) - beautiful smooth thin status bar
            fig_corr.add_trace(
                go.Heatmap(
                    z=[avg_corrs],
                    x=corr_df.columns,
                    y=['<b>Average</b>'],
                    colorscale=[[0.0, '#10b981'], [1.0, '#ef4444']],
                    zmin=avg_min,
                    zmax=avg_max,
                    text=np.round([avg_corrs], 2),
                    texttemplate="%{text}",
                    showscale=False,
                    hoverongaps=False,
                    hovertemplate="<b>%{x}</b><br>Average Correlation: %{z:.2f}<extra></extra>"
                ),
                row=2, col=1
            )
            
            fig_corr.update_layout(
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=40, r=40, t=10, b=40),
                font=dict(family="Inter", size=11),
                height=560
            )
            
            # Premium Axis Styling: Remove grids & tickmarks
            # Matrix (Row 1): show tick labels (stock names) at the bottom
            fig_corr.update_xaxes(showgrid=False, zeroline=False, showline=False, tickfont=dict(family="Inter", size=10, color="#475569", weight="bold"), row=1, col=1)
            
            # Average (Row 2): hide tick labels so the average line is a clean solid bar at the bottom
            fig_corr.update_xaxes(showgrid=False, zeroline=False, showline=False, showticklabels=False, row=2, col=1)
            
            fig_corr.update_yaxes(showgrid=False, zeroline=False, showline=False, tickfont=dict(family="Inter", size=10, color="#475569"))
            
        # 3. Calculate Contribution to Risk
        if is_dynamic and weights_pivot is not None:
            weights_filtered = weights_pivot[weights_pivot.index >= start_offset]
            weights_shifted = weights_filtered.shift(1).dropna(how='all')
            common_idx = asset_returns.index.intersection(weights_shifted.index)
            common_cols = [c for c in weights_shifted.columns if c in asset_returns.columns]
            weighted_returns_df = asset_returns.loc[common_idx, common_cols] * weights_shifted.loc[common_idx, common_cols]
            portfolio_returns = weighted_returns_df.sum(axis=1)
        else:
            weighted_returns_df = pd.DataFrame(index=asset_returns.index)
            for ticker, weight in weights_map.items():
                if ticker in asset_returns.columns:
                    weighted_returns_df[ticker] = asset_returns[ticker] * (weight / total_weight)
            portfolio_returns = weighted_returns_df.sum(axis=1)
            
        fig_ctr = build_risk_contribution_chart(weighted_returns_df, portfolio_returns, weights_map)
        
        return fig_vol, fig_corr, fig_ctr
        
    except Exception as e:
        import traceback; traceback.print_exc()
        return go.Figure(), go.Figure(), go.Figure()


@callback(
    [Output("risk-contribution-modal", "is_open"),
     Output("risk-contribution-modal-title", "children"),
     Output("risk-contribution-modal-body", "children")],
    [Input("risk-contribution-chart", "clickData"),
     Input("close-risk-contribution-modal", "n_clicks")],
    [State("risk-vol-period-selector", "value"),
     State("full-data-store", "data"),
     State("risk-contribution-modal", "is_open")],
    prevent_initial_call=True
)
def handle_risk_contribution_click(click_data, close_clicks, period, store_data, is_open):
    ctx = dash.callback_context
    if not ctx.triggered:
        return no_update, no_update, no_update
        
    triggered_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    if triggered_id == "close-risk-contribution-modal":
        return False, no_update, no_update
        
    if triggered_id == "risk-contribution-chart" and click_data:
        try:
            point = click_data['points'][0]
            ticker = point['y']
            
            results = store_data.get('results')
            meta = store_data.get('metadata')
            
            if not results or not meta:
                return True, "Error", "No backtest data loaded."
                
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
            
            # FX Conversion
            from analysis import get_fx_mappings
            fx_map = get_fx_mappings()
            
            for asset in valid_assets:
                a_ticker = clean_ticker(asset['ticker'])
                if asset['currency'] != base_ccy:
                    fx = clean_ticker(fx_map.get(asset['currency'], f"{asset['currency']}{base_ccy} CURNCY"))
                    if a_ticker in price_df.columns and fx in price_df.columns:
                        price_df[a_ticker] = price_df[a_ticker] * price_df[fx]
                        
            weights_map = {clean_ticker(a['ticker']): float(a['weight']) for a in valid_assets}
            total_weight = sum(weights_map.values()) or 1
            weight = weights_map.get(ticker, 0.0) / total_weight
            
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
                    
            # Filter period
            last_date = price_df.index.max()
            if period == "3M":
                start_offset = last_date - pd.DateOffset(months=3)
            elif period == "1M":
                start_offset = last_date - pd.DateOffset(months=1)
            else:
                start_offset = price_df.index.min()
                
            price_df_filtered = price_df[price_df.index >= start_offset]
            asset_returns = price_df_filtered.pct_change().dropna(how='all')
            
            if is_dynamic and weights_pivot is not None:
                weights_filtered = weights_pivot[weights_pivot.index >= start_offset]
                weights_shifted = weights_filtered.shift(1).dropna(how='all')
                common_idx = asset_returns.index.intersection(weights_shifted.index)
                common_cols = [c for c in weights_shifted.columns if c in asset_returns.columns]
                weighted_returns_df = asset_returns.loc[common_idx, common_cols] * weights_shifted.loc[common_idx, common_cols]
                portfolio_returns = weighted_returns_df.sum(axis=1)
                
                # Fetch dynamic weight on the last date
                last_w_date = weights_shifted.index.max()
                if last_w_date is not None:
                    weight = weights_shifted.loc[last_w_date].get(ticker, weight)
            else:
                weighted_returns_df = pd.DataFrame(index=asset_returns.index)
                for tk, w in weights_map.items():
                    if tk in asset_returns.columns:
                        weighted_returns_df[tk] = asset_returns[tk] * (w / total_weight)
                portfolio_returns = weighted_returns_df.sum(axis=1)
                
            # Align indices
            df_aligned = weighted_returns_df.copy()
            df_aligned['PORTFOLIO'] = portfolio_returns
            df_aligned = df_aligned.dropna()
            
            if df_aligned.empty or len(df_aligned) < 2:
                return True, f"Contribution Details: {ticker}", html.Div("Not enough data to calculate details.", className="text-muted")
                
            var_p = df_aligned['PORTFOLIO'].var()
            cov_i = df_aligned[ticker].cov(df_aligned['PORTFOLIO']) if ticker in df_aligned.columns else 0.0
            ctr = (cov_i / var_p) * 100 if var_p != 0 else 0.0
            
            p_vol = df_aligned['PORTFOLIO'].std() * np.sqrt(252) * 100
            cov_annualized = cov_i * 252 * 10000 # Scaling for clear presentation
            
            # Format numbers for presentation
            weight_pct = weight * 100
            
            # Generate Interpretation & Styles
            if ctr < 0:
                card_color = "success"
                card_title = "Diversificateur de Risque (Risk Diversifier)"
                card_body = f"L'actif **{ticker}** a une contribution au risque négative (**{ctr:.2f}%**). Cela signifie qu'il apporte de la diversification au portefeuille et réduit activement la volatilité globale de votre stratégie."
            elif ctr > weight_pct:
                card_color = "danger"
                card_title = "Contributeur Actif de Risque (Risk Contributor)"
                card_body = f"L'actif **{ticker}** représente **{weight_pct:.2f}%** du capital mais contribue à hauteur de **{ctr:.2f}%** au risque total du portefeuille. Son impact sur le risque est supérieur à sa taille en capital."
            else:
                card_color = "primary"
                card_title = "Contributeur Modéré de Risque"
                card_body = f"L'actif **{ticker}** représente **{weight_pct:.2f}%** du capital et contribue à hauteur de **{ctr:.2f}%** au risque total du portefeuille. Son profil de risque est modéré par rapport à son allocation."

            # Construct unweighted raw returns and align with portfolio returns for the table
            raw_asset_returns = asset_returns[ticker] if ticker in asset_returns.columns else pd.Series(0.0, index=portfolio_returns.index)
            df_table = pd.concat([raw_asset_returns, portfolio_returns], axis=1).dropna()
            df_table.columns = ['ASSET', 'PORTFOLIO']
            
            # Construct beautiful table rows
            table_rows = []
            for date, row_data in df_table.sort_index(ascending=False).iterrows():
                asset_val = row_data['ASSET']
                port_val = row_data['PORTFOLIO']
                
                a_val_fmt = f"{asset_val*100:+.3f}%"
                a_class = "py-1 text-end font-monospace text-danger" if asset_val < 0 else "py-1 text-end font-monospace text-success"
                
                p_val_fmt = f"{port_val*100:+.3f}%"
                p_class = "py-1 text-end font-monospace text-danger" if port_val < 0 else "py-1 text-end font-monospace text-success"
                
                table_rows.append(html.Tr([
                    html.Td(date.strftime('%d/%m/%Y'), className="py-1 text-start font-monospace text-secondary"),
                    html.Td(a_val_fmt, className=a_class),
                    html.Td(p_val_fmt, className=p_class)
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
                        html.Div(f"📊 Séries temporelles utilisées pour le calcul ({len(df_table)} jours)", className="fw-bold text-dark mb-2 mt-3", style={"fontSize": "13px"}),
                        html.Div([
                            html.Table([
                                html.Thead(
                                    html.Tr([
                                        html.Th("Date", className="py-2 text-start text-muted fw-bold"),
                                        html.Th(f"{ticker} Return", className="py-2 text-end text-muted fw-bold"),
                                        html.Th("Portfolio Return", className="py-2 text-end text-muted fw-bold")
                                    ])
                                ),
                                html.Tbody(table_rows)
                            ], className="table table-hover table-sm w-100 text-muted", style={"fontSize": "12px", "borderCollapse": "collapse"})
                        ], style={"maxHeight": "240px", "overflowY": "auto", "border": "1px solid #e2e8f0", "borderRadius": "6px", "padding": "12px", "backgroundColor": "#f8fafc"})
                    ])
                ], className="mb-4")
            ])

            # Modal Body UI
            body = html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.Div("Capital Weight Allocation", className="text-muted small"),
                            html.Div(f"{weight_pct:.2f}%", className="fs-3 fw-bold text-dark"),
                            html.Div("Taille du capital alloué", className="text-muted ultra-small")
                        ], className="bg-light p-3 rounded text-center border-start border-4 border-info h-100")
                    ], width=4),
                    dbc.Col([
                        html.Div([
                            html.Div("Contribution to Risk (CTR)", className="text-muted small"),
                            html.Div(f"{ctr:.2f}%", className="fs-3 fw-bold text-primary"),
                            html.Div("Risque total apporté", className="text-muted ultra-small")
                        ], className="bg-light p-3 rounded text-center border-start border-4 border-primary h-100")
                    ], width=4),
                    dbc.Col([
                        html.Div([
                            html.Div("Portfolio Volatility", className="text-muted small"),
                            html.Div(f"{p_vol:.2f}%", className="fs-3 fw-bold text-dark"),
                            html.Div("Volatilité globale (ann.)", className="text-muted ultra-small")
                        ], className="bg-light p-3 rounded text-center border-start border-4 border-secondary h-100")
                    ], width=4),
                ], className="mb-4 g-3"),
                
                dbc.Alert([
                    html.H5(card_title, className="alert-heading fw-bold"),
                    dcc.Markdown(card_body)
                ], color=card_color, className="mb-4 border-0 shadow-sm"),
                
                html.Div([
                    html.H6("Détail de la Formule Mathématique", className="fw-bold mb-3 text-muted small"),
                    html.Div([
                        html.Code("CTR_i = Cov(w_i * R_i, R_p) / Var(R_p)", className="d-block bg-dark text-white p-3 rounded mb-3 text-center font-monospace fs-5"),
                        html.Div([
                            html.Div([html.Span("Covariance Pondérée (Ann.) : ", className="fw-bold"), html.Span(f"{cov_annualized:.4f} bps")]),
                            html.Div([html.Span("Variance du Portefeuille (Ann.) : ", className="fw-bold"), html.Span(f"{(var_p * 252 * 10000):.4f} bps")]),
                            html.Div([html.Span("Rapport Cov / Var : ", className="fw-bold"), html.Span(f"{(cov_i / var_p):.4f} ({ctr:.2f}%)")]),
                        ], className="bg-light p-3 rounded border border-light text-muted small")
                    ])
                ], className="mb-4"),
                
                html.Div([
                    html.H6("Définition Financière", className="fw-bold mb-2 text-muted small"),
                    html.P("La contribution au risque (CTR) mesure la part de risque apportée par chaque actif au risque global du portefeuille. Elle dépend à la fois du poids de l'actif, de sa volatilité propre, et de ses corrélations avec les autres lignes du portefeuille.", className="text-muted small mb-0")
                ], className="bg-white p-3 rounded border border-light mb-4"),

                # Series Expander sits beautifully at the bottom, below the Definition Card!
                series_expander
            ])
            
            title = f"Risk Contribution Details: {ticker} ({period} Window)"
            return True, title, body
            
        except Exception as e:
            import traceback; traceback.print_exc()
            return True, "Calculation Error", html.Div(f"Failed to load details: {e}", className="text-danger")
            
    return is_open, no_update, no_update
