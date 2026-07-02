import plotly.graph_objects as go
import pandas as pd

def build_risk_contribution_chart(weighted_returns_df: pd.DataFrame, portfolio_returns: pd.Series, sort_by_weight_map: dict | None = None):
    """
    Calculates the Contribution to Risk (CTR) for each asset.
    CTR_i = Cov(w_i R_i, R_p) / Var(R_p)
    """
    if weighted_returns_df.empty or portfolio_returns.empty:
        return go.Figure()
        
    # Align indices just in case
    df = weighted_returns_df.copy()
    df['PORTFOLIO'] = portfolio_returns
    df = df.dropna()
    
    if df.empty or len(df) < 2:
        return go.Figure()
        
    var_p = df['PORTFOLIO'].var()
    if var_p == 0:
        return go.Figure()
        
    def clean_ticker(t):
        if not t: return ""
        t = str(t).strip().upper()
        for suffix in [" EQUITY", " INDEX", " CURNCY"]:
            if t.endswith(suffix):
                return t[:-len(suffix)].strip()
        return t

    ctr = {}
    for col in weighted_returns_df.columns:
        if col in df.columns:
            cov = df[col].cov(df['PORTFOLIO'])
            ctr[clean_ticker(col)] = (cov / var_p) * 100
            
    # Sort
    ctr_series = pd.Series(ctr)
    if sort_by_weight_map:
        clean_weights_map = {clean_ticker(k): float(v) for k, v in sort_by_weight_map.items()}
        sorted_keys = sorted(ctr_series.index, key=lambda x: clean_weights_map.get(x, 0.0))
        ctr_series = ctr_series.reindex(sorted_keys)
    else:
        ctr_series = ctr_series.sort_values(ascending=True)
    
    # Curated color scheme: Emerald for risk-diversifiers (negative), Indigo for risk-contributors (positive)
    colors = ['#10b981' if val < 0 else '#6366f1' for val in ctr_series.values]
    
    fig = go.Figure(go.Bar(
        x=ctr_series.values,
        y=ctr_series.index,
        orientation='h',
        marker=dict(
            color=colors,
            line=dict(width=0),
            cornerradius=4
        ),
        text=[f"{val:.1f}%" for val in ctr_series.values],
        textposition='outside',
        hovertemplate="<b>%{y}</b><br>Risk Contribution: %{x:.2f}%<extra></extra>"
    ))
    
    fig.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=40, t=10, b=10),
        xaxis=dict(showgrid=True, gridcolor="#f1f5f9", zeroline=True, zerolinecolor="#cbd5e1", title="Contribution (%)"),
        yaxis=dict(showgrid=False),
        height=380,
        font=dict(family="Inter", size=11)
    )
    
    return fig
