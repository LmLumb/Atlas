"""
charts/factor_regression.py
--------------------------
Performs multivariate linear regression of portfolio (and optionally benchmark) returns against
selected factor returns. Returns a summary table and a bar chart of 
beta exposures.
"""

import pandas as pd
import numpy as np
import plotly.express as px
import dash_bootstrap_components as dbc
from dash import html, dcc
import dash_ag_grid as dag

def run_factor_regression(target_returns: pd.Series, factor_returns_df: pd.DataFrame, benchmark_returns: pd.Series = None, bench_name: str = "Benchmark", target_name: str = "Portfolio", graph_id: str = "factor-bar-chart"):
    """
    Regress portfolio (and optionally benchmark) returns against multiple factors.
    
    Parameters
    ----------
    target_returns : pd.Series (daily returns in %)
    factor_returns_df : pd.DataFrame (daily returns in % for each factor)
    benchmark_returns : pd.Series or None (daily returns in % for benchmark)
    bench_name : str (name of benchmark)
    target_name : str (name of target)
    graph_id : str (Dash element ID for the Graph component)
    
    Returns
    -------
    layout : html.Div containing the regression results
    """
    if factor_returns_df.empty:
        return html.Div("No factors provided for regression.", className="text-muted")

    # Align dates
    if benchmark_returns is not None:
        combined = pd.concat([target_returns, benchmark_returns, factor_returns_df], axis=1)
        # Rename columns to avoid duplicates/confusion
        combined.columns = [target_name, 'Benchmark'] + factor_returns_df.columns.tolist()
        combined = combined.dropna()
    else:
        combined = pd.concat([target_returns, factor_returns_df], axis=1)
        combined.columns = [target_name] + factor_returns_df.columns.tolist()
        combined = combined.dropna()

    if len(combined) < 10:
        return html.Div("Not enough overlapping data for regression.", className="text-danger")

    y_p = combined[target_name].values
    factor_names = factor_returns_df.columns.tolist()
    X = combined[factor_names].values

    if benchmark_returns is not None:
        y_b = combined['Benchmark'].values

    # Add intercept (Alpha)
    X_with_intercept = np.column_stack([np.ones(X.shape[0]), X])
    
    try:
        # Target regression
        coeffs_p = np.linalg.lstsq(X_with_intercept, y_p, rcond=None)[0]
        alpha_p = coeffs_p[0]
        betas_p = coeffs_p[1:]
        
        y_hat_p = X_with_intercept @ coeffs_p
        ss_res_p = np.sum((y_p - y_hat_p)**2)
        ss_tot_p = np.sum((y_p - np.mean(y_p))**2)
        r_squared_p = 1 - (ss_res_p / ss_tot_p) if ss_tot_p > 0 else 0
        
        if benchmark_returns is not None:
            # Benchmark regression
            coeffs_b = np.linalg.lstsq(X_with_intercept, y_b, rcond=None)[0]
            alpha_b = coeffs_b[0]
            betas_b = coeffs_b[1:]
            
            y_hat_b = X_with_intercept @ coeffs_b
            ss_res_b = np.sum((y_b - y_hat_b)**2)
            ss_tot_b = np.sum((y_b - np.mean(y_b))**2)
            r_squared_b = 1 - (ss_res_b / ss_tot_b) if ss_tot_b > 0 else 0
            
            # Consolidated dataframe
            results_df = pd.DataFrame({
                'Factor': ['Alpha (Intercept)'] + factor_names,
                f'{target_name} Exposure': [alpha_p] + betas_p.tolist(),
                'Benchmark Exposure': [alpha_b] + betas_b.tolist()
            })
            
            # Melt for bar chart (excluding alpha)
            plot_df = results_df[1:].melt(
                id_vars=['Factor'],
                value_vars=[f'{target_name} Exposure', 'Benchmark Exposure'],
                var_name='Type',
                value_name='Exposure (Beta)'
            )
            
            # Map type to user-friendly label
            plot_df['Type'] = plot_df['Type'].replace({
                f'{target_name} Exposure': target_name,
                'Benchmark Exposure': bench_name if bench_name else 'Benchmark'
            })
            
            # Grouped bar chart
            fig = px.bar(
                plot_df,
                x='Factor', y='Exposure (Beta)',
                color='Type',
                barmode='group',
                title="Factor Exposures (Beta Coefficients)",
                template="plotly_white",
                color_discrete_map={
                    target_name: '#6366f1',  # Indigo
                    bench_name if bench_name else 'Benchmark': '#94a3b8'   # Slate / Cool grey
                }
            )
            fig.update_layout(
                font_family="Inter",
                margin=dict(t=50, b=30, l=40, r=40),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=None)
            )
            
            # Summary Row (4 columns)
            summary_row = dbc.Row([
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6(f"{target_name.upper()} R-SQUARED", className="text-muted small mb-1", style={"fontSize": "10px"}),
                        html.H4(f"{r_squared_p:.2%}", className="mb-0 fw-bold text-primary")
                    ], className="p-3")
                ], className="border shadow-sm"), width=3),
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6(f"{target_name.upper()} DAILY ALPHA", className="text-muted small mb-1", style={"fontSize": "10px"}),
                        html.H4(f"{alpha_p:+.4f}%", className="mb-0 fw-bold " + ("text-success" if alpha_p >= 0 else "text-danger"))
                    ], className="p-3")
                ], className="border shadow-sm"), width=3),
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6(f"{bench_name.upper()} R-SQUARED", className="text-muted small mb-1", style={"fontSize": "10px"}),
                        html.H4(f"{r_squared_b:.2%}", className="mb-0 fw-bold text-muted")
                    ], className="p-3")
                ], className="border shadow-sm"), width=3),
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6(f"{bench_name.upper()} DAILY ALPHA", className="text-muted small mb-1", style={"fontSize": "10px"}),
                        html.H4(f"{alpha_b:+.4f}%", className="mb-0 fw-bold " + ("text-success" if alpha_b >= 0 else "text-danger"))
                    ], className="p-3")
                ], className="border shadow-sm"), width=3),
            ], className="mb-4 g-3")
            
            # Grid columns
            columnDefs = [
                {"field": "Factor", "flex": 1.5},
                {"field": f"{target_name} Exposure", "flex": 1.2, 
                 "valueFormatter": {"function": "d3.format('.3f')(params.value)"}},
                {"field": "Benchmark Exposure", "flex": 1.2, 
                 "valueFormatter": {"function": "d3.format('.3f')(params.value)"}}
            ]
            
        else:
            # Target only
            results_df = pd.DataFrame({
                'Factor': ['Alpha (Intercept)'] + factor_names,
                'Exposure (Beta)': [alpha_p] + betas_p.tolist()
            })
            
            beta_values = results_df['Exposure (Beta)'][1:].tolist()
            max_abs_beta = max([abs(v) for v in beta_values] + [0.1])
            
            fig = px.bar(
                results_df[1:],
                x='Factor', y='Exposure (Beta)',
                title="Factor Exposures (Beta Coefficients)",
                template="plotly_white",
                color='Exposure (Beta)',
                color_continuous_scale='RdBu_r',
                range_color=[-max_abs_beta, max_abs_beta]
            )
            fig.update_layout(font_family="Inter", margin=dict(t=50, b=30, l=40, r=40))
            
            summary_row = dbc.Row([
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6(f"{target_name.upper()} MODEL R-SQUARED", className="text-muted small mb-1"),
                        html.H3(f"{r_squared_p:.2%}", className="mb-0 fw-bold")
                    ])
                ], className="border-0 shadow-sm"), width=6),
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6(f"{target_name.upper()} DAILY ALPHA", className="text-muted small mb-1"),
                        html.H3(f"{alpha_p:.4f}%", className="mb-0 fw-bold")
                    ])
                ], className="border-0 shadow-sm"), width=6),
            ], className="mb-4 g-3")
            
            columnDefs = [
                {"field": "Factor", "flex": 2},
                {"field": "Exposure (Beta)", "flex": 1, 
                 "valueFormatter": {"function": "d3.format('.3f')(params.value)"}}
            ]

        return html.Div([
            summary_row,
            dbc.Row([
                dbc.Col(dcc.Graph(figure=fig, id=graph_id, style={"height": "400px"}), width=7),
                dbc.Col([
                    html.H6("REGRESSION COEFFICIENTS", className="fw-bold mb-3 small"),
                    dag.AgGrid(
                        rowData=results_df.to_dict('records'),
                        columnDefs=columnDefs,
                        style={"height": "250px"},
                        className="ag-theme-balham shadow-sm"
                    )
                ], width=5)
            ])
        ])

    except Exception as e:
        return html.Div(f"Regression Error: {str(e)}", className="text-danger")


def run_benchmark_regression(portfolio_returns: pd.Series, benchmark_returns: pd.Series, bench_name: str = "Benchmark", target_name: str = "Portfolio"):
    """
    Simple linear regression (CAPM): Portfolio (or Stock) vs Benchmark.
    """
    if benchmark_returns is None or benchmark_returns.empty:
        return None

    # Align dates
    combined = pd.concat([portfolio_returns, benchmark_returns], axis=1).dropna()
    if len(combined) < 5:
        return None

    combined.columns = ['Target', 'Benchmark']

    y = combined['Target'].values
    X = combined['Benchmark'].values
    
    # Add intercept
    X_with_intercept = np.column_stack([np.ones(X.shape[0]), X])
    
    try:
        coeffs = np.linalg.lstsq(X_with_intercept, y, rcond=None)[0]
        alpha = coeffs[0]
        beta = coeffs[1]
        
        # R-squared
        y_hat = X_with_intercept @ coeffs
        ss_res = np.sum((y - y_hat)**2)
        ss_tot = np.sum((y - np.mean(y))**2)
        r2 = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0
        
        # Scatter Chart
        fig = px.scatter(
            combined, x="Benchmark", y="Target",
            labels={"Benchmark": f"{bench_name} Returns", "Target": f"{target_name} Returns"},
            trendline="ols",
            template="plotly_white",
            title=f"Beta Regression: {target_name} vs {bench_name}"
        )
        fig.update_traces(marker=dict(size=6, color='#3b82f6', opacity=0.6), line=dict(color='#ef4444'))
        fig.update_layout(font_family="Inter", margin=dict(t=40, b=20, l=20, r=20), height=300)
        
        # Display cards + Graph
        return html.Div([
            dbc.Row([
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6(f"BETA vs {bench_name}", className="text-muted small mb-1", style={"fontSize": "10px"}),
                        html.H4(f"{beta:.3f}", className="mb-0 fw-bold text-primary")
                    ], className="p-3")
                ], className="border shadow-sm"), width=4),
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6(f"DAILY ALPHA", className="text-muted small mb-1", style={"fontSize": "10px"}),
                        html.H4(f"{alpha:+.4f}%", className="mb-0 fw-bold " + ("text-success" if alpha >=0 else "text-danger"))
                    ], className="p-3")
                ], className="border shadow-sm"), width=4),
                dbc.Col(dbc.Card([
                    dbc.CardBody([
                        html.H6("R-SQUARED", className="text-muted small mb-1", style={"fontSize": "10px"}),
                        html.H4(f"{r2:.1%}", className="mb-0 fw-bold text-muted")
                    ], className="p-3")
                ], className="border shadow-sm"), width=4),
            ], className="g-3 mb-4"),
            dcc.Graph(figure=fig, id="capm-scatter-plot", config={'displayModeBar': False})
        ])
        
    except:
        return None
