import sqlite3
import pandas as pd

conn = sqlite3.connect("cache/market_data.db")
try:
    df = pd.read_sql("SELECT basket_id, ticker, weight FROM basket_constituents WHERE basket_id = 8", conn)
    print("Basket Constituents:")
    print(df.to_string())
except Exception as e:
    print(f"Error: {e}")
finally:
    conn.close()
