import sqlite3
import pandas as pd

conn = sqlite3.connect("cache/market_data.db")
query = """
SELECT * FROM historical_prices 
WHERE ticker = 'AKAM US EQUITY' 
AND (date LIKE '2026-02-%' OR date LIKE '2026-03-%') 
ORDER BY date
"""
df = pd.read_sql(query, conn)
print(df)
conn.close()
