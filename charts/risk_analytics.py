import numpy as np
import pandas as pd
from dash import html, dcc
import dash_bootstrap_components as dbc

def _build_var_table(hp95, hp99, pp95, pp99, hb95, hb99, pb95, pb99, rh95, rh99, rp95, rp99, hc95, hc99, hcb95, hcb99, hcr95, hcr99, bench_name):
    # If benchmark is not available, we can handle None
    bench_name = bench_name or "Benchmark"
    
    def format_diff(p_val, b_val):
        if p_val is None or b_val is None or np.isnan(p_val) or np.isnan(b_val):
            return "-"
        diff = (p_val - b_val) * 100  # in basis points (bps)
        sign = "+" if diff >= 0 else ""
        color = "text-danger" if diff > 0 else "text-success"
        return html.Span(f"{sign}{diff:.0f} bps", className=f"fw-semibold {color}")

    return html.Table([
        html.KeepAlive if False else html.Thead(
            html.Tr([
                html.Th("Method & Confidence Level", className="text-start pb-3 text-muted small fw-bold"),
                html.Th("Portfolio VaR/CVaR", className="text-end pb-3 text-primary small fw-bold"),
                html.Th(f"{bench_name} VaR/CVaR", className="text-end pb-3 text-muted small fw-bold"),
                html.Th("Diff (bps)", className="text-end pb-3 text-muted small fw-bold"),
                html.Th("Relative VaR/CVaR (Active)", className="text-end pb-3 text-info small fw-bold")
            ])
        ),
        html.Tbody([
            # Historical 95%
            html.Tr([
                html.Td([
                    html.Span("Historical VaR ", className="fw-semibold text-dark"),
                    html.Span("95%", className="badge bg-warning-subtle text-warning rounded-pill px-2", style={"fontSize": "10px"})
                ], className="py-3 border-bottom text-start"),
                html.Td(f"{hp95:.3f}%", className="py-3 border-bottom text-end fw-bold text-dark"),
                html.Td(f"{hb95:.3f}%" if hb95 is not None else "-", className="py-3 border-bottom text-end text-muted"),
                html.Td(format_diff(hp95, hb95), className="py-3 border-bottom text-end"),
                html.Td(f"{rh95:.3f}%" if rh95 is not None else "-", className="py-3 border-bottom text-end text-info fw-semibold")
            ]),
            # Historical 99%
            html.Tr([
                html.Td([
                    html.Span("Historical VaR ", className="fw-semibold text-dark"),
                    html.Span("99%", className="badge bg-danger-subtle text-danger rounded-pill px-2", style={"fontSize": "10px"})
                ], className="py-3 border-bottom text-start"),
                html.Td(f"{hp99:.3f}%", className="py-3 border-bottom text-end fw-bold text-dark"),
                html.Td(f"{hb99:.3f}%" if hb99 is not None else "-", className="py-3 border-bottom text-end text-muted"),
                html.Td(format_diff(hp99, hb99), className="py-3 border-bottom text-end"),
                html.Td(f"{rh99:.3f}%" if rh99 is not None else "-", className="py-3 border-bottom text-end text-info fw-semibold")
            ]),
            # Parametric 95%
            html.Tr([
                html.Td([
                    html.Span("Parametric VaR ", className="fw-semibold text-dark"),
                    html.Span("95%", className="badge bg-warning-subtle text-warning rounded-pill px-2", style={"fontSize": "10px"})
                ], className="py-3 border-bottom text-start"),
                html.Td(f"{pp95:.3f}%", className="py-3 border-bottom text-end fw-bold text-dark"),
                html.Td(f"{pb95:.3f}%" if pb95 is not None else "-", className="py-3 border-bottom text-end text-muted"),
                html.Td(format_diff(pp95, pb95), className="py-3 border-bottom text-end"),
                html.Td(f"{rp95:.3f}%" if rp95 is not None else "-", className="py-3 border-bottom text-end text-info fw-semibold")
            ]),
            # Parametric 99%
            html.Tr([
                html.Td([
                    html.Span("Parametric VaR ", className="fw-semibold text-dark"),
                    html.Span("99%", className="badge bg-danger-subtle text-danger rounded-pill px-2", style={"fontSize": "10px"})
                ], className="py-3 border-bottom text-start"),
                html.Td(f"{pp99:.3f}%", className="py-3 border-bottom text-end fw-bold text-dark"),
                html.Td(f"{pb99:.3f}%" if pb99 is not None else "-", className="py-3 border-bottom text-end text-muted"),
                html.Td(format_diff(pp99, pb99), className="py-3 border-bottom text-end"),
                html.Td(f"{rp99:.3f}%" if rp99 is not None else "-", className="py-3 border-bottom text-end text-info fw-semibold")
            ]),
            # Historical CVaR 95%
            html.Tr([
                html.Td([
                    html.Span("Historical CVaR (ES) ", className="fw-semibold text-dark"),
                    html.Span("95%", className="badge bg-warning-subtle text-warning rounded-pill px-2", style={"fontSize": "10px"})
                ], className="py-3 border-bottom text-start"),
                html.Td(f"{hc95:.3f}%" if hc95 is not None else "-", className="py-3 border-bottom text-end fw-bold text-dark"),
                html.Td(f"{hcb95:.3f}%" if hcb95 is not None else "-", className="py-3 border-bottom text-end text-muted"),
                html.Td(format_diff(hc95, hcb95), className="py-3 border-bottom text-end"),
                html.Td(f"{hcr95:.3f}%" if hcr95 is not None else "-", className="py-3 border-bottom text-end text-info fw-semibold")
            ]),
            # Historical CVaR 99%
            html.Tr([
                html.Td([
                    html.Span("Historical CVaR (ES) ", className="fw-semibold text-dark"),
                    html.Span("99%", className="badge bg-danger-subtle text-danger rounded-pill px-2", style={"fontSize": "10px"})
                ], className="py-3 border-bottom text-start"),
                html.Td(f"{hc99:.3f}%" if hc99 is not None else "-", className="py-3 border-bottom text-end fw-bold text-dark"),
                html.Td(f"{hcb99:.3f}%" if hcb99 is not None else "-", className="py-3 border-bottom text-end text-muted"),
                html.Td(format_diff(hc99, hcb99), className="py-3 border-bottom text-end"),
                html.Td(f"{hcr99:.3f}%" if hcr99 is not None else "-", className="py-3 border-bottom text-end text-info fw-semibold")
            ])
        ])
    ], className="w-100 font-family-Inter", style={"borderCollapse": "collapse"})

def calculate_risk_metrics(daily_p_ret, daily_b_ret, asset_tickers, weights_map, price_df, total_weight, up_bench):
    # Calculate Daily VaR metrics (expressed as positive % loss)
    hp95 = -np.percentile(daily_p_ret, 5) * 100
    hp99 = -np.percentile(daily_p_ret, 1) * 100
    mean_p = daily_p_ret.mean()
    std_p = daily_p_ret.std()
    pp95 = -(mean_p - 1.64485 * std_p) * 100
    pp99 = -(mean_p - 2.32635 * std_p) * 100
    
    hb95, hb99, pb95, pb99 = None, None, None, None
    rh95, rh99, rp95, rp99 = None, None, None, None
    if daily_b_ret is not None and not daily_b_ret.empty:
        hb95 = -np.percentile(daily_b_ret, 5) * 100
        hb99 = -np.percentile(daily_b_ret, 1) * 100
        mean_b = daily_b_ret.mean()
        std_b = daily_b_ret.std()
        pb95 = -(mean_b - 1.64485 * std_b) * 100
        pb99 = -(mean_b - 2.32635 * std_b) * 100

        # Relative VaR of active returns (Portfolio - Benchmark)
        aligned = pd.concat([daily_p_ret, daily_b_ret], axis=1).dropna()
        if len(aligned) > 1:
            active_ret = aligned.iloc[:, 0] - aligned.iloc[:, 1]
            rh95 = -np.percentile(active_ret, 5) * 100
            rh99 = -np.percentile(active_ret, 1) * 100
            mean_act = active_ret.mean()
            std_act = active_ret.std()
            rp95 = -(mean_act - 1.64485 * std_act) * 100
            rp99 = -(mean_act - 2.32635 * std_act) * 100

    # Calculate Daily CVaR (Expected Shortfall) values
    hc95 = -daily_p_ret[daily_p_ret <= -hp95/100].mean() * 100 if len(daily_p_ret[daily_p_ret <= -hp95/100]) > 0 else hp95
    hc99 = -daily_p_ret[daily_p_ret <= -hp99/100].mean() * 100 if len(daily_p_ret[daily_p_ret <= -hp99/100]) > 0 else hp99

    hcb95, hcb99 = None, None
    hcr95, hcr99 = None, None
    if daily_b_ret is not None and not daily_b_ret.empty:
        hcb95 = -daily_b_ret[daily_b_ret <= -hb95/100].mean() * 100 if len(daily_b_ret[daily_b_ret <= -hb95/100]) > 0 else hb95
        hcb99 = -daily_b_ret[daily_b_ret <= -hb99/100].mean() * 100 if len(daily_b_ret[daily_b_ret <= -hb99/100]) > 0 else hb99

        # Relative Historical CVaR
        aligned = pd.concat([daily_p_ret, daily_b_ret], axis=1).dropna()
        if len(aligned) > 1:
            active_ret = aligned.iloc[:, 0] - aligned.iloc[:, 1]
            hcr95 = -active_ret[active_ret <= -rh95/100].mean() * 100 if len(active_ret[active_ret <= -rh95/100]) > 0 else rh95
            hcr99 = -active_ret[active_ret <= -rh99/100].mean() * 100 if len(active_ret[active_ret <= -rh99/100]) > 0 else rh99

    # Calculate Monthly scaled VaR & CVaR metrics (scaled by sqrt(21))
    scaling_factor = np.sqrt(21)
    hp95_m = hp95 * scaling_factor
    hp99_m = hp99 * scaling_factor
    pp95_m = pp95 * scaling_factor
    pp99_m = pp99 * scaling_factor
    
    hb95_m = hb95 * scaling_factor if hb95 is not None else None
    hb99_m = hb99 * scaling_factor if hb99 is not None else None
    pb95_m = pb95 * scaling_factor if pb95 is not None else None
    pb99_m = pb99 * scaling_factor if pb99 is not None else None
    
    rh95_m = rh95 * scaling_factor if rh95 is not None else None
    rh99_m = rh99 * scaling_factor if rh99 is not None else None
    rp95_m = rp95 * scaling_factor if rp95 is not None else None
    rp99_m = rp99 * scaling_factor if rp99 is not None else None

    hc95_m = hc95 * scaling_factor if hc95 is not None else None
    hc99_m = hc99 * scaling_factor if hc99 is not None else None
    hcb95_m = hcb95 * scaling_factor if hcb95 is not None else None
    hcb99_m = hcb99 * scaling_factor if hcb99 is not None else None
    hcr95_m = hcr95 * scaling_factor if hcr95 is not None else None
    hcr99_m = hcr99 * scaling_factor if hcr99 is not None else None

    # Build Daily risk contribution data list
    tickers_aligned = [t for t in asset_tickers if t in price_df.columns]
    daily_contrib_data = []
    if len(tickers_aligned) > 0:
        asset_returns = price_df[tickers_aligned].pct_change().dropna(how='all')
        if not asset_returns.empty:
            w_dict = {t: weights_map.get(t, 0.0) / total_weight for t in tickers_aligned}
            w = np.array([w_dict[t] for t in tickers_aligned])
            cov = asset_returns.fillna(0).cov()
            p_var = w.T @ cov @ w
            p_vol = np.sqrt(p_var) if p_var > 0 else 0
            if p_vol > 0:
                cov_p = cov @ w
                betas = cov_p / (p_vol ** 2)
                for i, t in enumerate(tickers_aligned):
                    weight = w_dict[t]
                    beta = betas.iloc[i]
                    mvar = beta * pp95
                    comp_var = weight * mvar
                    contrib_pct = weight * beta * 100
                    daily_contrib_data.append({
                        "ticker": t,
                        "weight": float(weight),
                        "beta": float(beta),
                        "mvar": float(mvar),
                        "comp_var": float(comp_var),
                        "contrib_pct": float(contrib_pct)
                    })
                daily_contrib_data = sorted(daily_contrib_data, key=lambda x: x["contrib_pct"], reverse=True)

    monthly_contrib_data = []
    for item in daily_contrib_data:
        monthly_contrib_data.append({
            "ticker": item["ticker"],
            "weight": item["weight"],
            "beta": item["beta"],
            "mvar": item["mvar"] * scaling_factor,
            "comp_var": item["comp_var"] * scaling_factor,
            "contrib_pct": item["contrib_pct"]
        })

    store_data = {
        "daily_var_metrics": [hp95, hp99, pp95, pp99, hb95, hb99, pb95, pb99, rh95, rh99, rp95, rp99, hc95, hc99, hcb95, hcb99, hcr95, hcr99, up_bench],
        "monthly_var_metrics": [hp95_m, hp99_m, pp95_m, pp99_m, hb95_m, hb99_m, pb95_m, pb99_m, rh95_m, rh99_m, rp95_m, rp99_m, hc95_m, hc99_m, hcb95_m, hcb99_m, hcr95_m, hcr99_m, up_bench],
        "daily_contrib_data": daily_contrib_data,
        "monthly_contrib_data": monthly_contrib_data
    }
    
    return pp95, store_data, hp95, hp99
