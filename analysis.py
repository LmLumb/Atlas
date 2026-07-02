import pandas as pd
import sqlite3
import os
from datetime import datetime
from utils.bbg_wrapper import fetch_bbg_history

# Configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "cache", "market_data.db")
os.makedirs(os.path.join(BASE_DIR, "cache"), exist_ok=True)

def _get_connection():
    """Establish a connection to the SQLite database."""
    return sqlite3.connect(DB_PATH, timeout=30)

def init_db():
    """Initialize the database schema and run migrations."""
    conn = _get_connection()
    try:
        # 1. Table for historical prices (The Cache)
        conn.execute("CREATE TABLE IF NOT EXISTS historical_prices (ticker TEXT, date TEXT, price REAL, PRIMARY KEY (ticker, date))")
        
        # 2. Table for Backtest Metadata (Logs)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS saved_backtests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                start_date TEXT,
                end_date TEXT,
                periodicity TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE TABLE IF NOT EXISTS backtest_tickers (backtest_id INTEGER, ticker TEXT, weight REAL)")
        
        # 3. Table for Baskets (Templates)
        conn.execute("CREATE TABLE IF NOT EXISTS baskets (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
        conn.execute("CREATE TABLE IF NOT EXISTS basket_constituents (basket_id INTEGER, ticker TEXT, weight REAL)")
        
        # 4. Migrations
        try: conn.execute("ALTER TABLE basket_constituents ADD COLUMN currency TEXT DEFAULT 'USD'")
        except: pass
        try: conn.execute("ALTER TABLE backtest_tickers ADD COLUMN currency TEXT DEFAULT 'USD'")
        except: pass
        try: conn.execute("ALTER TABLE baskets ADD COLUMN benchmark_ticker TEXT DEFAULT 'SPX Index'")
        except: pass
        try: conn.execute("ALTER TABLE baskets ADD COLUMN benchmark_ccy TEXT DEFAULT 'USD'")
        except: pass
        try: conn.execute("ALTER TABLE saved_backtests ADD COLUMN basket_id INTEGER")
        except: pass
        try: conn.execute("ALTER TABLE saved_backtests ADD COLUMN base_ccy TEXT DEFAULT 'USD'")
        except: pass
        try: conn.execute("ALTER TABLE saved_backtests ADD COLUMN benchmark_ticker TEXT")
        except: pass
        try: conn.execute("ALTER TABLE saved_backtests ADD COLUMN benchmark_ccy TEXT DEFAULT 'USD'")
        except: pass
        try: conn.execute("ALTER TABLE saved_backtests ADD COLUMN factor_set_id INTEGER")
        except: pass
        try: conn.execute("ALTER TABLE baskets ADD COLUMN factor_set_id INTEGER")
        except: pass
        try: conn.execute("ALTER TABLE baskets ADD COLUMN is_dynamic INTEGER DEFAULT 0")
        except: pass
        try: conn.execute("ALTER TABLE baskets ADD COLUMN issuer_id INTEGER")
        except: pass
        try: conn.execute("ALTER TABLE baskets ADD COLUMN isin TEXT")
        except: pass
        try: conn.execute("ALTER TABLE baskets ADD COLUMN is_deleted INTEGER DEFAULT 0")
        except: pass
        
        # New Table for Issuers
        conn.execute("CREATE TABLE IF NOT EXISTS issuers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE)")
        try: conn.execute("INSERT OR IGNORE INTO issuers (name) VALUES ('UBS')")
        except: pass
        try: conn.execute("INSERT OR IGNORE INTO issuers (name) VALUES ('Goldman Sachs')")
        except: pass
        
        # 5. Table for Factor Sets
        conn.execute("CREATE TABLE IF NOT EXISTS factor_sets (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
        conn.execute("CREATE TABLE IF NOT EXISTS factor_components (factor_set_id INTEGER, name TEXT, ticker_num TEXT, ticker_den TEXT)")
        
        try: conn.execute("ALTER TABLE factor_sets ADD COLUMN is_default INTEGER DEFAULT 0")
        except: pass
        
        # 6. Table for FX Mappings
        conn.execute("CREATE TABLE IF NOT EXISTS fx_mappings (currency TEXT PRIMARY KEY, bbg_ticker TEXT)")
        
        # 7. Table for dynamic weights
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dynamic_basket_weights (
                basket_id INTEGER,
                date TEXT,
                ticker TEXT,
                weight REAL,
                currency TEXT DEFAULT 'USD',
                PRIMARY KEY (basket_id, date, ticker)
            )
        """)
        
        # 8. Table for dynamic basket prices (RPL / NAV)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dynamic_basket_prices (
                basket_id INTEGER,
                date TEXT,
                price REAL,
                PRIMARY KEY (basket_id, date)
            )
        """)
        
        # 9. Table for settings
        conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        
        conn.commit()
    finally:
        conn.close()

# Run initialization when module is imported
try:
    init_db()
except Exception as e:
    print(f"Warning: Database initialization failed: {e}")

def _save_to_db(df: pd.DataFrame):
    if df is None or df.empty: return
    conn = _get_connection()
    try:
        if 'PX_LAST' in df.columns:
            df = df.rename(columns={'PX_LAST': 'price', 'Ticker': 'ticker', 'Date': 'date'})
        df_to_save = df[['ticker', 'date', 'price']]
        for _, row in df_to_save.iterrows():
            try:
                conn.execute("INSERT OR REPLACE INTO historical_prices (ticker, date, price) VALUES (?, ?, ?)",
                             (row['ticker'], row['date'], row['price']))
            except: pass
    finally:
        conn.commit()
        conn.close()

def _fetch_from_bbg(tickers: list, start_dt: str, end_dt: str, periodicity: str) -> pd.DataFrame:
    if not tickers: return pd.DataFrame()
    period_map = {"D": "DAILY", "W": "WEEKLY", "M": "MONTHLY"}
    bbg_period = period_map.get(periodicity, "DAILY")
    try:
        return fetch_bbg_history(tickers, ["PX_LAST"], start_dt, end_dt, bbg_period)
    except Exception as e:
        print(f"Error fetching from BBG: {e}")
        return pd.DataFrame()

def run_analysis(tickers: list, start_date: str, end_date: str, periodicity: str) -> tuple[list | None, list]:
    logs = []
    if not tickers: return None, ["Error: No tickers provided"]
    
    # Enforce n-1 policy: The maximum allowed end date is the last available business day.
    last_bday = (datetime.now() - pd.tseries.offsets.BDay(1)).replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Standardize dates and include the previous business day as a base for returns
    req_start_ts = pd.to_datetime(start_date)
    start_dt = (req_start_ts - pd.tseries.offsets.BDay(1)).strftime('%Y-%m-%d')
    
    req_end_ts = pd.to_datetime(end_date)
    if req_end_ts > last_bday:
        req_end_ts = last_bday
    end_dt = req_end_ts.strftime('%Y-%m-%d')
    base_start_ts = req_start_ts - pd.tseries.offsets.BDay(1)

    conn = _get_connection()

    for ticker in tickers:
        ticker = ticker.strip().upper()
        
        fetched_ticker = ticker
        if not ticker.endswith(" EQUITY") and not ticker.endswith(" INDEX") and not ticker.endswith(" CURNCY"):
            if " " in ticker:
                fetched_ticker = f"{ticker} EQUITY"
            else:
                fetched_ticker = f"{ticker} INDEX"
                
        ticker_options = list(set([ticker, fetched_ticker]))
        placeholders = ','.join(['?'] * len(ticker_options))
        res = pd.read_sql(f"SELECT MIN(date) as min_d, MAX(date) as max_d FROM historical_prices WHERE ticker IN ({placeholders})", conn, params=ticker_options)
        min_cached, max_cached = res['min_d'].iloc[0], res['max_d'].iloc[0]
        
        if min_cached is None:
            logs.append(f"[{ticker}] NO CACHE - Querying Bloomberg...")
            new_data = _fetch_from_bbg([fetched_ticker], start_dt, end_dt, periodicity)
            if not new_data.empty:
                fetched_dates = sorted(new_data['Date'].unique())
                for d in fetched_dates:
                    logs.append(f"[{ticker}] FETCHED: {d}")
                logs.append(f"[{ticker}] Successfully cached {len(fetched_dates)} points.")
            _save_to_db(new_data)
        else:
            min_cached_ts, max_cached_ts = pd.to_datetime(min_cached), pd.to_datetime(max_cached)
            # Check if we need data before the cache (including our base day)
            if base_start_ts < min_cached_ts:
                logs.append(f"[{ticker}] PARTIAL CACHE - Fetching prefix...")
                pre_data = _fetch_from_bbg([fetched_ticker], base_start_ts.strftime('%Y-%m-%d'), (min_cached_ts - pd.Timedelta(days=1)).strftime('%Y-%m-%d'), periodicity)
                if not pre_data.empty:
                    fetched_dates = sorted(pre_data['Date'].unique())
                    for d in fetched_dates:
                        logs.append(f"[{ticker}] FETCHED: {d}")
                _save_to_db(pre_data)
            else:
                logs.append(f"[{ticker}] CACHE HIT (Start)")
            
            # Check if we need data after the cache
            if req_end_ts > max_cached_ts:
                logs.append(f"[{ticker}] PARTIAL CACHE - Fetching suffix...")
                post_data = _fetch_from_bbg([fetched_ticker], (max_cached_ts + pd.Timedelta(days=1)).strftime('%Y-%m-%d'), req_end_ts.strftime('%Y-%m-%d'), periodicity)
                if not post_data.empty:
                    fetched_dates = sorted(post_data['Date'].unique())
                    for d in fetched_dates:
                        logs.append(f"[{ticker}] FETCHED: {d}")
                _save_to_db(post_data)
            else:
                logs.append(f"[{ticker}] CACHE HIT (End)")
                
    tickers_expanded = []
    for t in tickers:
        t = t.strip().upper()
        tickers_expanded.append(t)
        if not t.endswith(" EQUITY") and not t.endswith(" INDEX") and not t.endswith(" CURNCY"):
            if " " in t:
                tickers_expanded.append(f"{t} EQUITY")
            else:
                tickers_expanded.append(f"{t} INDEX")
    tickers_expanded = list(set(tickers_expanded))
    
    placeholders = ','.join(['?'] * len(tickers_expanded))
    query = f"SELECT ticker as Ticker, date as Date, price as Price FROM historical_prices WHERE ticker IN ({placeholders}) AND date >= ? AND date <= ? ORDER BY ticker, date"
    final_df = pd.read_sql(query, conn, params=(*tickers_expanded, start_dt, end_dt))
    conn.close()
    
    if not final_df.empty:
        # Normalize Ticker column to match requested tickers (strip suffixes if requested that way)
        def map_ticker(t):
            t_upper = t.upper()
            for req_t in tickers:
                req_t_upper = req_t.upper()
                if t_upper == req_t_upper:
                    return req_t
                if t_upper == f"{req_t_upper} EQUITY" or t_upper == f"{req_t_upper} INDEX" or t_upper == f"{req_t_upper} CURNCY":
                    return req_t
            return t
        final_df['Ticker'] = final_df['Ticker'].apply(map_ticker)
        results = final_df.to_dict('records')
    else:
        results = None
        
    return results, logs

# --- Backtest Management ---
def save_backtest(name: str, start_date: str, end_date: str, periodicity: str, ticker_data: list, 
                  basket_id: int = None, base_ccy: str = "USD", bench_ticker: str = None, 
                  bench_ccy: str = "USD", factor_set_id: int = None):
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO saved_backtests 
            (name, start_date, end_date, periodicity, basket_id, base_ccy, benchmark_ticker, benchmark_ccy, factor_set_id) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (name, start_date, end_date, periodicity, basket_id, base_ccy, bench_ticker, bench_ccy, factor_set_id))
        bt_id = cursor.lastrowid
        for item in ticker_data:
            if item.get('ticker'):
                cursor.execute("INSERT INTO backtest_tickers (backtest_id, ticker, weight, currency) VALUES (?, ?, ?, ?)",
                               (bt_id, item['ticker'].upper(), item['weight'], item.get('currency', 'USD')))
        conn.commit()
        return bt_id
    finally: conn.close()

def load_backtest_results(bt_id: int):
    """Reconstructs the full analysis results and metadata from a saved backtest ID."""
    conn = _get_connection()
    try:
        row = pd.read_sql("SELECT * FROM saved_backtests WHERE id = ?", conn, params=(bt_id,)).iloc[0]
        tickers_df = pd.read_sql("SELECT ticker, weight, currency FROM backtest_tickers WHERE backtest_id = ?", conn, params=(bt_id,))
        
        factor_set_id = row['factor_set_id']
        if pd.isna(factor_set_id): factor_set_id = None
        else: factor_set_id = int(factor_set_id)
        
        bench_ticker = row['benchmark_ticker']
        if pd.isna(bench_ticker): bench_ticker = "SPX Index"
        
        bench_ccy = row['benchmark_ccy']
        if pd.isna(bench_ccy): bench_ccy = "USD"
        
        base_ccy = row['base_ccy']
        if pd.isna(base_ccy): base_ccy = "USD"

        # Get factors if available
        factors = []
        if factor_set_id is not None:
            factors = pd.read_sql("SELECT name, ticker_num, ticker_den FROM factor_components WHERE factor_set_id = ?", 
                                  conn, params=(factor_set_id,)).to_dict('records')
        
        # Re-fetch or use cache for the price data
        tickers = tickers_df['ticker'].tolist()
        # Include benchmark AND factor component tickers so regression has the data it needs
        factor_tickers = []
        for f in factors:
            if f.get('ticker_num'): factor_tickers.append(f['ticker_num'].upper())
            if f.get('ticker_den') and f['ticker_den'] not in ('', '1'): factor_tickers.append(f['ticker_den'].upper())
            
        fx_tickers = []
        for _, t_row in tickers_df.iterrows():
            if t_row['currency'] != base_ccy:
                fx_tickers.append(f"{t_row['currency']}{base_ccy} CURNCY")
        if bench_ccy != base_ccy:
            fx_tickers.append(f"{bench_ccy}{base_ccy} CURNCY")
        
        all_tickers = list(set(tickers + [bench_ticker.upper()] + factor_tickers + fx_tickers))
        
        results, _ = run_analysis(all_tickers, row['start_date'], row['end_date'], row['periodicity'])

        basket_id = row['basket_id']
        if pd.isna(basket_id):
            basket_id = None
        else:
            basket_id = int(basket_id)

        is_dynamic = False
        if basket_id is not None:
            res_dyn = conn.execute("SELECT is_dynamic FROM baskets WHERE id = ?", (basket_id,)).fetchone()
            if res_dyn and res_dyn[0]:
                is_dynamic = True
        
        return {
            'results': results,
            'metadata': {
                'valid_assets': tickers_df.to_dict('records'),
                'base_ccy': base_ccy,
                'bench_ticker': bench_ticker,
                'bench_ccy': bench_ccy,
                'active_factors': factors,
                'factor_set_id': factor_set_id,
                'timestamp': row['created_at'],
                'bt_id': bt_id,
                'is_dynamic': is_dynamic,
                'basket_id': basket_id
            },
            'params': {
                'start_date': row['start_date'],
                'end_date': row['end_date'],
                'periodicity': row['periodicity']
            }
        }
    finally: conn.close()

def get_saved_backtests(basket_id: int = None):
    conn = _get_connection()
    try:
        if basket_id is not None:
            df = pd.read_sql("SELECT * FROM saved_backtests WHERE basket_id = ? ORDER BY created_at DESC", conn, params=(basket_id,))
        else:
            df = pd.read_sql("SELECT * FROM saved_backtests ORDER BY created_at DESC", conn)
        return df.to_dict('records')
    finally: conn.close()

def delete_backtest(bt_id: int):
    """Deletes a saved backtest."""
    conn = _get_connection()
    try:
        conn.execute("DELETE FROM saved_backtests WHERE id = ?", (bt_id,))
        conn.execute("DELETE FROM backtest_tickers WHERE backtest_id = ?", (bt_id,))
        conn.commit()
    finally:
        conn.close()

def load_backtest_details(bt_id: int):
    """Retrieves tickers and weights for a specific backtest."""
    conn = _get_connection()
    try:
        df = pd.read_sql("SELECT ticker, weight, currency FROM backtest_tickers WHERE backtest_id = ?", conn, params=(bt_id,))
        return df.to_dict('records')
    finally:
        conn.close()

def get_last_backtest_for_basket(basket_id: int):
    """Returns the ID of the most recent backtest for a specific basket."""
    conn = _get_connection()
    try:
        df = pd.read_sql("SELECT id FROM saved_backtests WHERE basket_id = ? ORDER BY created_at DESC LIMIT 1", conn, params=(basket_id,))
        return int(df.iloc[0]['id']) if not df.empty else None
    finally:
        conn.close()

# --- Basket Management ---
def save_basket(name: str, ticker_data: list, bench_ticker: str = "SPX Index", 
                bench_ccy: str = "USD", factor_set_id: int = None, is_dynamic: bool = False,
                issuer_name: str = None, isin: str = None):
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        
        issuer_id = None
        if issuer_name:
            cursor.execute("SELECT id FROM issuers WHERE name = ?", (issuer_name,))
            res = cursor.fetchone()
            if res:
                issuer_id = res[0]
                
        # Check if exists to preserve ID
        cursor.execute("SELECT id FROM baskets WHERE name = ?", (name,))
        row = cursor.fetchone()
        if row:
            b_id = row[0]
            cursor.execute("UPDATE baskets SET benchmark_ticker = ?, benchmark_ccy = ?, factor_set_id = ?, is_dynamic = ?, issuer_id = ?, isin = ? WHERE id = ?", 
                           (bench_ticker.upper() if bench_ticker else "SPX Index", bench_ccy, factor_set_id, 1 if is_dynamic else 0, issuer_id, isin, b_id))
            cursor.execute("DELETE FROM basket_constituents WHERE basket_id = ?", (b_id,))
        else:
            cursor.execute("INSERT INTO baskets (name, benchmark_ticker, benchmark_ccy, factor_set_id, is_dynamic, issuer_id, isin) VALUES (?, ?, ?, ?, ?, ?, ?)", 
                           (name, bench_ticker.upper() if bench_ticker else "SPX Index", bench_ccy, factor_set_id, 1 if is_dynamic else 0, issuer_id, isin))
            b_id = cursor.lastrowid
            
        for item in ticker_data:
            if item.get('ticker'):
                cursor.execute("INSERT INTO basket_constituents (basket_id, ticker, weight, currency) VALUES (?, ?, ?, ?)",
                               (b_id, item['ticker'].upper(), item['weight'], item.get('currency', 'USD')))
        conn.commit()
    finally: conn.close()

def get_baskets(include_deleted=False):
    conn = _get_connection()
    try:
        base_q = """
            SELECT b.*, i.name as issuer_name
            FROM baskets b
            LEFT JOIN issuers i ON b.issuer_id = i.id
        """
        if include_deleted:
            df = pd.read_sql(base_q + " ORDER BY b.name", conn)
        else:
            df = pd.read_sql(base_q + " WHERE b.is_deleted = 0 ORDER BY b.name", conn)
        return df.to_dict('records')
    finally: conn.close()

def get_basket_details(basket_id: int):
    conn = _get_connection()
    try:
        # Get benchmark & factor info
        df_meta = pd.read_sql("SELECT benchmark_ticker, benchmark_ccy, factor_set_id, is_dynamic FROM baskets WHERE id = ?", conn, params=(basket_id,))
        meta = df_meta.iloc[0].to_dict() if not df_meta.empty else {"benchmark_ticker": "SPX Index", "benchmark_ccy": "USD", "factor_set_id": None, "is_dynamic": 0}
        
        # Get constituents
        if meta.get('is_dynamic'):
            df_const = pd.read_sql("""
                SELECT ticker, weight, currency 
                FROM dynamic_basket_weights 
                WHERE basket_id = ? 
                AND date = (SELECT MAX(date) FROM dynamic_basket_weights WHERE basket_id = ?)
            """, conn, params=(basket_id, basket_id))
            
            if df_const.empty:
                df_const = pd.read_sql("SELECT ticker, weight, currency FROM basket_constituents WHERE basket_id = ?", conn, params=(basket_id,))
        else:
            df_const = pd.read_sql("SELECT ticker, weight, currency FROM basket_constituents WHERE basket_id = ?", conn, params=(basket_id,))
        
        # Handle NaN values for JSON serialization
        factor_set_id = meta.get('factor_set_id')
        if pd.isna(factor_set_id):
            factor_set_id = None
        else:
            factor_set_id = int(factor_set_id)
            
        bench_ticker = meta.get('benchmark_ticker')
        if pd.isna(bench_ticker): bench_ticker = "SPX Index"
        
        bench_ccy = meta.get('benchmark_ccy')
        if pd.isna(bench_ccy): bench_ccy = "USD"
        
        return {
            "constituents": df_const.to_dict('records'),
            "benchmark_ticker": bench_ticker,
            "benchmark_ccy": bench_ccy,
            "factor_set_id": factor_set_id,
            "is_dynamic": bool(meta.get('is_dynamic', 0))
        }
    finally: conn.close()

def delete_basket(b_id: int):
    conn = _get_connection()
    try:
        conn.execute("UPDATE baskets SET is_deleted = 1 WHERE id = ?", (b_id,))
        conn.commit()
    finally: conn.close()
    
def restore_basket(b_id: int):
    conn = _get_connection()
    try:
        conn.execute("UPDATE baskets SET is_deleted = 0 WHERE id = ?", (b_id,))
        conn.commit()
    finally: conn.close()

def get_full_cache():
    conn = _get_connection()
    try:
        df = pd.read_sql("SELECT ticker as Ticker, date as Date, price as Price FROM historical_prices ORDER BY ticker, date DESC", conn)
        return df.to_dict('records') if not df.empty else None
    finally: conn.close()

# --- Factor Management ---
def save_factor_set(name: str, factor_data: list, is_default: bool = False):
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        # If this is default, unset all others
        if is_default:
            cursor.execute("UPDATE factor_sets SET is_default = 0")
        
        # Check if a factor set with this name already exists to preserve its ID
        cursor.execute("SELECT id FROM factor_sets WHERE name = ?", (name,))
        row = cursor.fetchone()
        if row:
            fs_id = row[0]
            cursor.execute("UPDATE factor_sets SET is_default = ? WHERE id = ?", (1 if is_default else 0, fs_id))
            # Delete old components to replace them
            cursor.execute("DELETE FROM factor_components WHERE factor_set_id = ?", (fs_id,))
        else:
            cursor.execute("INSERT INTO factor_sets (name, is_default) VALUES (?, ?)", (name, 1 if is_default else 0))
            fs_id = cursor.lastrowid
            
        for item in factor_data:
            if item.get('ticker_num') or item.get('ticker_den'):
                cursor.execute("INSERT INTO factor_components (factor_set_id, name, ticker_num, ticker_den) VALUES (?, ?, ?, ?)",
                               (fs_id, item.get('name', 'Unnamed'), item.get('ticker_num', '').upper(), item.get('ticker_den', '').upper()))
        conn.commit()
    finally: conn.close()

def get_factor_sets():
    conn = _get_connection()
    try:
        df = pd.read_sql("SELECT * FROM factor_sets ORDER BY is_default DESC, name", conn)
        return df.to_dict('records')
    finally: conn.close()

def get_default_factor_set():
    """Returns the details of the default factor set if any."""
    conn = _get_connection()
    try:
        df = pd.read_sql("SELECT id FROM factor_sets WHERE is_default = 1 LIMIT 1", conn)
        if not df.empty:
            return get_factor_set_details(int(df.iloc[0]['id']))
        return []
    finally: conn.close()

def get_factor_set_details(fs_id: int):
    conn = _get_connection()
    try:
        df = pd.read_sql("SELECT name, ticker_num, ticker_den FROM factor_components WHERE factor_set_id = ?", conn, params=(fs_id,))
        return df.to_dict('records')
    finally: conn.close()

def delete_factor_set(fs_id: int):
    conn = _get_connection()
    try:
        conn.execute("DELETE FROM factor_sets WHERE id = ?", (fs_id,))
        conn.execute("DELETE FROM factor_components WHERE factor_set_id = ?", (fs_id,))
        conn.commit()
    finally: conn.close()


def get_all_tables():
    """Returns a list of all table names in the database."""
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        return [r[0] for r in cursor.fetchall()]
    finally: conn.close()


def get_table_data(table_name: str):
    """Returns all rows from a specific table as a list of dicts."""
    conn = _get_connection()
    try:
        df = pd.read_sql(f"SELECT * FROM {table_name}", conn)
        return df.to_dict('records') if not df.empty else []
    except: return []
    finally: conn.close()

# --- FX Mappings ---
def get_fx_mappings():
    """Returns a dict mapping currency codes (e.g. 'EUR') to Bloomberg tickers (e.g. 'EURUSD CURNCY')."""
    conn = _get_connection()
    try:
        df = pd.read_sql("SELECT currency, bbg_ticker FROM fx_mappings", conn)
        return df.set_index('currency')['bbg_ticker'].to_dict()
    except Exception: return {}
    finally: conn.close()

def save_fx_mappings(mappings_dict: dict):
    """Saves a dictionary of FX mappings to the database."""
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM fx_mappings")
        for ccy, ticker in mappings_dict.items():
            if ccy and ticker:
                cursor.execute("INSERT INTO fx_mappings (currency, bbg_ticker) VALUES (?, ?)", 
                               (ccy.strip().upper(), ticker.strip().upper()))
        conn.commit()
    finally: conn.close()

# --- Dynamic Weights ---
def save_dynamic_weights(basket_id: int, date: str, ticker_data: list):
    """Saves daily drifting weights for a dynamic portfolio."""
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM dynamic_basket_weights WHERE basket_id = ? AND date = ?", (basket_id, date))
        for item in ticker_data:
            if item.get('ticker'):
                cursor.execute("INSERT INTO dynamic_basket_weights (basket_id, date, ticker, weight, currency) VALUES (?, ?, ?, ?, ?)",
                               (basket_id, date, item['ticker'].upper(), item['weight'], item.get('currency', 'USD')))
        conn.commit()
    finally: conn.close()

def get_dynamic_weights(basket_id: int, date: str = None):
    """Retrieves drifting weights. If date is None, returns all history."""
    conn = _get_connection()
    try:
        if date:
            df = pd.read_sql("SELECT date, ticker, weight, currency FROM dynamic_basket_weights WHERE basket_id = ? AND date = ?", conn, params=(basket_id, date))
        else:
            df = pd.read_sql("SELECT date, ticker, weight, currency FROM dynamic_basket_weights WHERE basket_id = ? ORDER BY date", conn, params=(basket_id,))
        return df.to_dict('records')
    finally: conn.close()

# --- Dynamic Prices (RPL/NAV) ---
def save_dynamic_price(basket_id: int, date: str, price: float):
    """Saves daily RPL/NAV price for a dynamic portfolio."""
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM dynamic_basket_prices WHERE basket_id = ? AND date = ?", (basket_id, date))
        cursor.execute("INSERT INTO dynamic_basket_prices (basket_id, date, price) VALUES (?, ?, ?)",
                       (basket_id, date, price))
        conn.commit()
    finally: conn.close()

def get_dynamic_prices(basket_id: int):
    """Retrieves all historical RPL/NAV prices for a dynamic portfolio."""
    conn = _get_connection()
    try:
        df = pd.read_sql("SELECT date, price FROM dynamic_basket_prices WHERE basket_id = ? ORDER BY date", conn, params=(basket_id,))
        return df
    finally: conn.close()


def compute_and_save_missing_prices(basket_id: int):
    """
    Computes and saves missing daily prices for a dynamic portfolio
    based on historical weights and constituent prices.
    """
    conn = _get_connection()
    try:
        # 1. Get the latest date with a price in dynamic_basket_prices
        res = conn.execute(
            "SELECT MAX(date) FROM dynamic_basket_prices WHERE basket_id = ?",
            (basket_id,)
        ).fetchone()
        
        last_price_date = res[0] if res else None
        if not last_price_date:
            print(f"[Compute Price] No base price found for basket {basket_id}. Cannot compute missing prices.")
            return
            
        # 2. Get all dates with weights after last_price_date
        df_w_dates = pd.read_sql(
            "SELECT DISTINCT date FROM dynamic_basket_weights WHERE basket_id = ? AND date > ? ORDER BY date",
            conn, params=(basket_id, last_price_date)
        )
        if df_w_dates.empty:
            return
            
        target_dates = df_w_dates['date'].tolist()
        
        # 3. Get the base price
        base_price_val = conn.execute(
            "SELECT price FROM dynamic_basket_prices WHERE basket_id = ? AND date = ?",
            (basket_id, last_price_date)
        ).fetchone()[0]
        
        # 4. Load weights for the basket
        df_weights = pd.read_sql(
            "SELECT date, ticker, weight FROM dynamic_basket_weights WHERE basket_id = ?",
            conn, params=(basket_id,)
        )
        if df_weights.empty:
            return
            
        # Clean tickers
        def clean_ticker(t):
            if not t: return ""
            t = str(t).strip().upper()
            for suffix in [" EQUITY", " INDEX", " CURNCY"]:
                if t.endswith(suffix):
                    return t[:-len(suffix)].strip()
            return t
            
        df_weights['ticker'] = df_weights['ticker'].apply(clean_ticker)
        df_weights['date'] = pd.to_datetime(df_weights['date'])
        
        all_constituents = df_weights['ticker'].unique().tolist()
        
        # Fetch/cache constituent prices in DB from last_price_date to max target date
        start_fetch_date = last_price_date
        end_fetch_date = max(target_dates)
        
        # run_analysis will fetch and cache prices in the DB
        run_analysis(all_constituents, start_fetch_date, end_fetch_date, "D")
        
        # Now query historical_prices from the DB
        expanded_tickers = []
        for t in all_constituents:
            expanded_tickers.extend([t, f"{t} EQUITY", f"{t} INDEX"])
        expanded_tickers = list(set(expanded_tickers))
        placeholders_exp = ",".join(["?"] * len(expanded_tickers))
        
        query_prices = f"""
            SELECT ticker, date, price 
            FROM historical_prices 
            WHERE ticker IN ({placeholders_exp}) AND date >= ? AND date <= ?
            ORDER BY ticker, date
        """
        
        df_prices_raw = pd.read_sql(query_prices, conn, params=(*expanded_tickers, start_fetch_date, end_fetch_date))
        df_prices_raw['ticker'] = df_prices_raw['ticker'].apply(clean_ticker)
        df_prices_raw = df_prices_raw.drop_duplicates(subset=['date', 'ticker'])
        
        # Pivot prices
        price_pivot = df_prices_raw.pivot(index='date', columns='ticker', values='price')
        price_pivot.index = pd.to_datetime(price_pivot.index)
        
        # Reindex to all business days from start_fetch_date to end_fetch_date
        all_business_days = pd.date_range(start=start_fetch_date, end=end_fetch_date, freq='B')
        price_pivot = price_pivot.reindex(all_business_days).ffill()
        
        # Pivot weights
        weights_pivot = df_weights.pivot(index='date', columns='ticker', values='weight')
        weights_pivot = weights_pivot.reindex(all_business_days).bfill().ffill()
        
        # Calculate daily returns of constituents
        asset_returns = price_pivot.pct_change()
        
        # Shift weights: yesterday's weights are used for today's returns
        weights_shifted = weights_pivot.shift(1)
        
        # Reconstruct basket price
        current_price = base_price_val
        last_dt = pd.to_datetime(last_price_date)
        
        cursor = conn.cursor()
        for dt in all_business_days:
            if dt <= last_dt:
                continue
                
            dt_str = dt.strftime('%Y-%m-%d')
            
            # If the date is one of our target dates
            if dt_str in target_dates:
                # Calculate return for this day
                day_w = weights_shifted.loc[dt]
                day_r = asset_returns.loc[dt]
                
                # Check if we have weights and returns
                if day_w.dropna().empty or day_r.dropna().empty:
                    ret_val = 0.0
                else:
                    ret_val = (day_r * day_w).sum()
                    current_price = current_price * (1 + ret_val)
                    
                # Save to DB
                cursor.execute(
                    "INSERT OR REPLACE INTO dynamic_basket_prices (basket_id, date, price) VALUES (?, ?, ?)",
                    (basket_id, dt_str, float(current_price))
                )
                
        conn.commit()
    finally:
        conn.close()


def get_setting(key: str, default: str = None) -> str:
    """Gets a setting from the settings table."""
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row[0] if row else default
    except Exception:
        return default
    finally:
        conn.close()


def set_setting(key: str, value: str):
    """Sets a setting in the settings table."""
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
        conn.commit()
    except Exception as e:
        print(f"Warning: Failed to save setting {key}: {e}")
    finally:
        conn.close()


def refresh_all_dynamic_portfolios():
    """
    Refreshes weights and prices for all dynamic portfolios (UBS & Goldman Sachs).
    """
    import os
    from datetime import datetime
    
    # 1. Check if already run today
    today_str = datetime.today().strftime('%Y-%m-%d')
    last_refresh = get_setting('last_daily_refresh')
    if last_refresh == today_str:
        print(f"[Daily Refresh] Already completed today ({today_str}). Skipping.")
        return
        
    print(f"[Daily Refresh] Starting daily refresh for {today_str}...")
    
    # Get dynamic portfolios
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT b.isin, i.name as issuer_name, b.name 
            FROM baskets b
            JOIN issuers i ON b.issuer_id = i.id
            WHERE b.is_dynamic = 1 AND b.is_deleted = 0 AND b.isin IS NOT NULL AND b.isin != ''
        """)
        rows = cursor.fetchall()
    except Exception as e:
        print(f"[Daily Refresh] Failed to load dynamic baskets: {e}")
        rows = []
    finally:
        conn.close()
        
    if not rows:
        print("[Daily Refresh] No dynamic portfolios found to refresh.")
        set_setting('last_daily_refresh', today_str)
        return
        
    # Import refresh scripts
    try:
        from scripts.fetch_ubs_weights import update_ubs_weights
        from scripts.catchup_ubs_weights import get_stored_token
    except Exception as e:
        print(f"[Daily Refresh] Error importing UBS refresh script: {e}")
        update_ubs_weights = None
        
    try:
        from scripts.fetch_gs_weights import update_gs_weights
    except Exception as e:
        print(f"[Daily Refresh] Error importing GS refresh script: {e}")
        update_gs_weights = None
        
    ubs_token = get_stored_token() if 'get_stored_token' in locals() else ""
    
    for isin, issuer, name in rows:
        print(f"[Daily Refresh] Refreshing {name} ({issuer}, ISIN: {isin})...")
        if issuer == 'UBS' and update_ubs_weights:
            if ubs_token:
                try:
                    update_ubs_weights(isin, ubs_token)
                    print(f"[Daily Refresh] Successfully refreshed UBS portfolio {name}.")
                except Exception as ex:
                    print(f"[Daily Refresh] Error refreshing UBS portfolio {name}: {ex}")
            else:
                print(f"[Daily Refresh] Skipped UBS portfolio {name} because no token was found.")
        elif issuer == 'Goldman Sachs' and update_gs_weights:
            try:
                update_gs_weights(isin)
                print(f"[Daily Refresh] Successfully refreshed GS portfolio {name}.")
            except Exception as ex:
                print(f"[Daily Refresh] Error refreshing GS portfolio {name}: {ex}")
                
    set_setting('last_daily_refresh', today_str)
    print("[Daily Refresh] Daily refresh completed.")
