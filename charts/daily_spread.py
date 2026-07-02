import plotly.graph_objects as go
import pandas as pd

def build_daily_spread_chart(portfolio_returns: pd.Series, rpl_returns: pd.Series):
    """
    Builds a bar chart showing the daily performance difference (spread)
    between the backtested portfolio and the real ISIN RPL.
    Spread = Portfolio Return - ISIN RPL Return
    """
    if portfolio_returns.empty or rpl_returns.empty:
        return go.Figure()

    # Align indices
    common_idx = portfolio_returns.index.intersection(rpl_returns.index)
    if common_idx.empty:
        return go.Figure()

    p_ret = portfolio_returns.loc[common_idx]
    r_ret = rpl_returns.loc[common_idx]

    # Calculate spread in percentage
    spread = (p_ret - r_ret) * 100

    df = pd.DataFrame({'Date': common_idx, 'Spread': spread.values})

    # Visual design: Indigo for outperformance (positive spread), Orange for underperformance (negative spread)
    colors = ['#6366f1' if val >= 0 else '#f97316' for val in df['Spread']]

    fig = go.Figure(go.Bar(
        x=df['Date'],
        y=df['Spread'],
        marker=dict(
            color=colors,
            line=dict(width=0),
        ),
        hovertemplate="<b>%{x|%Y-%m-%d}</b><br>Daily Return Spread: %{y:+.3f}%<extra></extra>"
    ))

    fig.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        title=dict(
            text="Daily Outperformance Spread (Portfolio - ISIN RPL) in %",
            font=dict(family="Inter", size=13, color="#475569", weight="bold"),
        ),
        margin=dict(l=40, r=40, t=50, b=20),
        xaxis=dict(showgrid=True, gridcolor="#f1f5f9", title=None),
        yaxis=dict(showgrid=True, gridcolor="#f1f5f9", title="Spread (%)", zeroline=True, zerolinecolor="#cbd5e1"),
        height=220,
        font=dict(family="Inter", size=11)
    )

    return fig
