import sqlite3
import pandas as pd

conn = sqlite3.connect("cache/market_data.db")
try:
    df = pd.read_sql("SELECT DISTINCT ticker FROM historical_prices LIMIT 10", conn)
    print("Tickers in historical_prices:")
    print(df.to_string())
    
    df_weights = pd.read_sql("SELECT DISTINCT ticker FROM dynamic_basket_weights LIMIT 10", conn)
    print("\nTickers in dynamic_basket_weights:")
    print(df_weights.to_string())
except Exception as e:
    print(f"Error: {e}")
finally:
    conn.close()
