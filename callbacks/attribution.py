"""
callbacks/attribution.py
------------------------
Inline monthly performance attribution.
"""

import dash
from dash import html, dcc, Input, Output, State, callback, no_update
import dash_ag_grid as dag
import dash_bootstrap_components as dbc
import pandas as pd
import numpy as np
import plotly.express as px

MONTH_MAP = {
    'Jan': 1, 'Feb': 2, 'Mar': 3,  'Apr': 4,
    'May': 5, 'Jun': 6, 'Jul': 7,  'Aug': 8,
    'Sep': 9, 'Oct': 10, 'Nov': 11, 'Dec': 12,
}

@callback(
    [Output("attribution-month-selector", "options"),
     Output("attribution-month-selector", "value")],
    [Input("heatmap-returns", "clickData"),
     Input("full-data-store", "data")],
    [State("attribution-month-selector", "value")]
)
def populate_and_sync_attribution_dropdown(click_data, store_data, current_value):
    if not store_data:
        return [], None
    
    results = store_data.get('results')
    if not results:
        return [], None
        
    try:
        df = pd.DataFrame(results)
        df['Date'] = pd.to_datetime(df['Date'])
        
        # Get all unique months in the data
        df['MonthYear'] = df['Date'].dt.strftime('%b %Y')
        
        # Order them chronologically (get the first date of each month to sort)
        df['SortDate'] = df['Date'].dt.to_period('M').dt.to_timestamp()
        months_ordered = df[['SortDate', 'MonthYear']].sort_values('SortDate').drop_duplicates('MonthYear')
        
        options = [{"label": row['MonthYear'], "value": row['MonthYear']} for _, row in months_ordered.iterrows()]
        
        selected_value = options[-1]['value'] if options else None
        
        ctx = dash.callback_context
        triggered_id = ctx.triggered[0]['prop_id'] if ctx.triggered else ''
        
        if "heatmap-returns" in triggered_id and click_data:
            # Clic sur le heatmap : sélectionner le mois cliqué
            point = click_data['points'][0]
            year = point['y']
            month_name = point['x']
            clicked_month = f"{month_name} {year}"
            if any(o['value'] == clicked_month for o in options):
                selected_value = clicked_month
        elif "full-data-store" in triggered_id:
            # Nouveau store chargé : préserver la valeur courante si elle est toujours valide
            if current_value and any(o['value'] == current_value for o in options):
                selected_value = current_value
                
        return options, selected_value
    except Exception as e:
        print(f"Error populating attribution dropdown: {e}")
        return [], None


@callback(
    Output("inline-attribution-container", "children"),
    [Input("attribution-month-selector", "value")],
    [State("full-data-store", "data"),
     State("ticker-store",    "data")]
)
def update_inline_attribution(selected_month, store_data, ticker_data):
    if not selected_month or not store_data:
        return html.Div("Select a month to view attribution.", className="text-muted p-3 text-center")
        
    try:
        month_name, year = selected_month.split(" ")
        month = MONTH_MAP.get(month_name)
        if month is None:
            return html.Div("Invalid month format.", className="text-muted p-3 text-center")
            
        results = store_data.get('results')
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
        price_df.index = pd.to_datetime(price_df.index)
        price_df = price_df.apply(pd.to_numeric, errors='coerce')
        # Normalise column names to match clean_ticker() output (strip BBG suffixes)
        price_df.columns = [clean_ticker(c) for c in price_df.columns]
        price_df = price_df.loc[:, ~price_df.columns.duplicated()]  # drop dupe cols if any

        # Handle FX and Bench logic to match portfolio
        meta = store_data.get('metadata', {})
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
        total_w = sum(weights_map.values()) or 1
        
        # Filter data up to the selected month end
        target_date = pd.Timestamp(year=int(year), month=month, day=1) + pd.offsets.MonthEnd(0)
        start_of_month = target_date - pd.offsets.MonthBegin(1)
        prev_prices = price_df[price_df.index < start_of_month]
        
        if not prev_prices.empty:
            base_date = prev_prices.index.max()
            month_prices = price_df[(price_df.index >= base_date) & (price_df.index <= target_date)]
        else:
            month_prices = price_df[(price_df.index >= start_of_month) & (price_df.index <= target_date)]
        
        if month_prices.empty:
            return html.Div("No data for this month.", className="text-muted p-3 text-center")
            
        # Optional: check if basket is dynamic
        is_dynamic = meta.get('is_dynamic', False)
        basket_id = meta.get('basket_id')
        if is_dynamic and basket_id:
            from analysis import _get_connection
            conn = _get_connection()
            try:
                # Find the latest weights on or before the start_of_month
                weights_df = pd.read_sql("SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ? AND date <= ? ORDER BY date DESC", conn, params=(basket_id, start_of_month.strftime('%Y-%m-%d')))
                if not weights_df.empty:
                    # Get the most recent date available
                    latest_date = weights_df['date'].max()
                    weights_df = weights_df[weights_df['date'] == latest_date]
                    
                    latest_w = weights_df.set_index('ticker')['weight']
                    weights_map = {t: float(latest_w[t]) for t in latest_w.index if t in asset_tickers}
                    total_w = sum(weights_map.values()) or 1
            except Exception as e:
                print(f"Error fetching dynamic weights for attribution: {e}")
            finally:
                conn.close()

        attrib_data = []
        for ticker in asset_tickers:
            if ticker not in month_prices.columns: continue
            series = month_prices[ticker].dropna()
            if len(series) < 2: continue
            
            ret = (series.iloc[-1] / series.iloc[0] - 1) * 100
            weight = weights_map.get(ticker, 0) / total_w
            contrib_bps = ret * weight * 100
            
            attrib_data.append({
                'Ticker': ticker,
                'Return (%)': ret,
                'Weight (%)': weight * 100,
                'Contrib (bps)': contrib_bps
            })
            
        if not attrib_data:
            return html.Div("No constituents found for this month.", className="text-muted p-3 text-center")
            
        df_res = pd.DataFrame(attrib_data).sort_values('Contrib (bps)', ascending=False)
        
        fig = px.bar(df_res, x='Ticker', y='Contrib (bps)', color='Contrib (bps)',
                     color_continuous_scale='RdYlGn', title=f"Contribution to Monthly Return (bps) - {selected_month}")
        fig.update_layout(template="plotly_white", font_family="Inter", margin=dict(t=40, b=20, l=20, r=20), height=350)
        
        return html.Div([
            dbc.Row([
                dbc.Col(dcc.Graph(figure=fig), width=6),
                dbc.Col(
                    dag.AgGrid(
                        rowData=df_res.to_dict('records'),
                        columnDefs=[
                            {"field": "Ticker", "flex": 2},
                            {"field": "Return (%)", "valueFormatter": {"function": "d3.format('.2f')(params.value) + '%'"}, "flex": 1},
                            {"field": "Weight (%)", "valueFormatter": {"function": "d3.format('.1f')(params.value) + '%'"}, "flex": 1},
                            {"field": "Contrib (bps)", "valueFormatter": {"function": "d3.format('.0f')(params.value)"}, "flex": 1},
                        ],
                        style={"height": "350px"},
                        className="ag-theme-balham"
                    ), width=6
                )
            ])
        ])
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return html.Div(f"Error computing attribution: {e}", className="text-danger p-3")
