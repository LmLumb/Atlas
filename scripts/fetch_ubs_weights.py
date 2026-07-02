import requests
import pandas as pd
from datetime import date, timedelta, datetime
import sys
import os

# Add parent directory to path so we can import from analysis
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from analysis import save_dynamic_weights, save_dynamic_price, _get_connection

BASE_URL = "https://neo.ubs.com/api"
VAL_ENDPOINT = "/ged-amc/external/report/v1/valuation/{isin}/{dt}"
LOG_FILE = r"C:\Users\AndreaPoli\pyproject\UBS API\log.txt"

def log_ok(run_date: str):
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} ¦ OK ¦ ran for {run_date}\n")
    except Exception as e:
        print(f"Failed to write log: {e}")

def log_error(run_date: str, error_msg: str):
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} ¦ NOT OK ¦ ran for {run_date} ¦ {error_msg}\n")
    except Exception as e:
        print(f"Failed to write log: {e}")

def last_business_day(d: date | None = None) -> str:
    if d is None:
        d = date.today()-timedelta(days=1)
    if d.weekday() == 5:
        d = d - timedelta(days=1)
    elif d.weekday() == 6:
        d = d - timedelta(days=2)
    return d.strftime("%Y-%m-%d")

def get_valuation_report(isin: str, dt: str, token: str) -> dict:
    url = BASE_URL + VAL_ENDPOINT.format(isin=isin, dt=dt)
    headers = {"Authorization": f"Bearer {token}"}

    r = requests.get(url, headers=headers, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} for {dt}: {r.text[:500]}")
    return r.json()

def fetch_content(isin: str, token:str, dt:str | None = None) -> pd.DataFrame:
    dt = dt or last_business_day()
    rep = get_valuation_report(isin,dt,token)
    as_of = rep.get("asOfDate")
    amc_isin = rep.get("amc", {}).get("isin")
    rpl = rep.get("amc", {}).get("rpl")
    equity_items = rep.get("constituents",{}).get("EQUITY", [])

    rows=[]
    for it in equity_items:
        if not isinstance(it,dict):
            continue
        rows.append({
            "asOfDate": datetime.strptime(as_of, "%Y-%m-%d").strftime("%Y-%m-%d"),
            "amc_isin": amc_isin,
            "instrument": it.get("bbTicker"),
            "percentageWeight": it.get("percentageWeight"),
            "rpl": rpl
        })
    df=pd.DataFrame(rows)
    return df, as_of

def update_ubs_weights(isin: str, token: str, dt: str | None = None):
    try:
        df, v_date = fetch_content(isin, token, dt)
        
        # Find basket_id for this ISIN
        conn = _get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM baskets WHERE isin = ? AND is_dynamic = 1 AND is_deleted = 0", (isin,))
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            print(f"No dynamic basket found for ISIN {isin}")
            log_error(v_date, f"No dynamic basket found for ISIN {isin}")
            return
            
        basket_id = row[0]
        
        # Convert df to ticker_data list
        ticker_data = []
        rpl_value = None
        for _, r in df.iterrows():
            ticker_data.append({
                'ticker': r['instrument'],
                'weight': float(r['percentageWeight']) / 100.0  # Always divide by 100 to get decimal weight
            })
            if 'rpl' in r and pd.notna(r['rpl']):
                rpl_value = float(r['rpl'])
                
        # If df was empty, let's try to get RPL directly
        if not ticker_data or rpl_value is None:
            try:
                rep = get_valuation_report(isin, v_date or dt or last_business_day(), token)
                rpl_value = rep.get("amc", {}).get("rpl")
            except: pass
            
        # Save to dynamic_basket_weights
        if ticker_data:
            save_dynamic_weights(basket_id, v_date, ticker_data)
            
        # Save to dynamic_basket_prices
        if rpl_value is not None:
            save_dynamic_price(basket_id, v_date, float(rpl_value))
            print(f"Saved dynamic price {rpl_value} for basket {basket_id} on {v_date}")
            
        log_ok(v_date)
        print(f"Successfully updated weights and prices for basket {basket_id} on {v_date}")
        
    except Exception as e:
        print(f"Error: {e}")
        log_error(dt or last_business_day(), str(e))

if __name__ == "__main__":
    ISIN = "CH1511403995"
    TOKEN = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJqdGkiOiJmNWJhYzk4NC1jYmQwLTRiNTctYWZhYS1lMGY4NjVlMTg1MWQiLCJpc3MiOiJOZW8gUGxhdGZvcm0gSldUIEF1dGhvcml6YXRpb24gU2VydmljZSIsImF1ZCI6Ii9nZWQtYW1jL2V4dGVybmFsIiwic3ViIjoiVENDNzliMGMwYTU4YzJlNDRiNjhiOWU0YzI5OWU0MTVlYWQiLCJpYXQiOjE3NzYzMjgzNDYsImV4cCI6MTgwNzgzMzYwMH0.RFzsAz4Yc5s2ZZx-VKZyRKnV7J_U7djdpcw5zDYS7rsYh0IozDJi4_MWghGVS-PDCqVV6Dh37zjNL4Vd8yRTlXZtFffjRQ4NtB34xoe29k2VQEC9Vq8zzW_FNv330tMVuOLiSkEblAcUS4V-L65nuXjpF0mmzcKCqL2m_JO5Cm5F5g6sRl73wxoLKH5khg2R4oXsj_ml0fjqc5YoglDayIzM_SiWuWAbNTQj8dwQF--BHiLrWUhIDVi4T5_ub84XTQP8O23B95YXh-OWpoq-Ct-tGQ3i0oiOqinXM0qzWpI3dcw5vCeI6CoUrOFVAP8PrENMxG5BNEJVyKHae9UIMw"
    
    if len(sys.argv) > 1:
        ISIN = sys.argv[1]
    if len(sys.argv) > 2:
        TOKEN = sys.argv[2]
        
    update_ubs_weights(ISIN, TOKEN)
