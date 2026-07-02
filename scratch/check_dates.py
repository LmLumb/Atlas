import sys; sys.path.insert(0, '.')
from analysis import _get_connection
import pandas as pd

conn = _get_connection()
tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print("Tables:", tables)
if tables:
    # Show last backtest date ranges
    for t in tables[:5]:
        print(f"\nTable: {t}")
        df = pd.read_sql(f"SELECT * FROM {t} LIMIT 3", conn)
        print(df.to_string())
conn.close()
