import sqlite3
conn = sqlite3.connect("cache/market_data.db")
cursor = conn.cursor()
cursor.execute("PRAGMA table_info(baskets)")
for row in cursor.fetchall():
    print(row)
conn.close()
