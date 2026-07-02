import pandas as pd
from utils.bbg_wrapper import fetch_bbg_history

def run_portfolio_analysis(table_data, start_date, end_date, periodicity):
    """
    Main function to fetch data and calculate performance.
    Returns a cleaned DataFrame with results.
    """
    # 1. Parse and format tickers
    raw_tickers = [row['ticker'].strip().upper() for row in table_data if row.get('ticker')]
    bbg_tickers = [f"{t} Equity" if " " not in t else t for t in raw_tickers]
    
    if not bbg_tickers:
        return None

    # 2. Fetch Data (mapping periodicity)
    period_map = {"D": "DAILY", "W": "WEEKLY", "M": "MONTHLY"}
    df = fetch_bbg_history(bbg_tickers, ["PX_LAST"], start_date, end_date, period_map.get(periodicity, "DAILY"))
    
    if df.empty:
        return None

    # 3. Calculate Performance
    # We group by Ticker and take the first and last valid prices
    results = df.groupby('Ticker').agg({
        'PX_LAST': ['first', 'last', 'count']
    }).reset_index()
    
    results.columns = ['Ticker', 'Start Price', 'End Price', 'Points']
    results['Performance'] = (results['End Price'] / results['Start Price'] - 1)
    
    return results
