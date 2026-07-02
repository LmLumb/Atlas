import sys
import os
import time
import pandas as pd
from datetime import datetime

# Add parent directory to sys.path so imports work correctly
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.fetch_ubs_weights import update_ubs_weights

def get_stored_token() -> str:
    path = r"C:\Users\AndreaPoli\pyproject\UBS API\token.txt"
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception as e:
            print(f"Error reading token file: {e}")
    return ""

def run_catchup(isin: str, token: str = None, start_date_str: str = "2025-12-22"):
    if not token or not token.strip():
        token = get_stored_token()
        
    if not token or not token.strip():
        msg = "No token provided and no token found in C:\\Users\\AndreaPoli\\pyproject\\UBS API\\token.txt"
        print(msg)
        return {"success": False, "error": msg}

    from analysis import _get_connection
    print("=" * 60)
    print(f"UBS WEIGHTS CATCH-UP RUN")
    print(f"ISIN: {isin}")
    print(f"Start Date: {start_date_str}")
    print("=" * 60)
    
    # Find basket_id for this ISIN
    conn = _get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM baskets WHERE isin = ? AND is_dynamic = 1 AND is_deleted = 0", (isin,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        msg = f"No active dynamic basket found for ISIN {isin}"
        print(msg)
        return {"success": False, "error": msg}
        
    basket_id = row[0]
    
    # Query existing dates in dynamic_basket_prices
    df_p = pd.read_sql(
        "SELECT DISTINCT date FROM dynamic_basket_prices WHERE basket_id = ?",
        conn, params=(basket_id,)
    )
    existing_dates = set(df_p['date'].tolist())
    conn.close()
    
    # Calculate business days from start_date to today
    today_str = datetime.today().strftime("%Y-%m-%d")
    try:
        bdays = pd.bdate_range(start=start_date_str, end=today_str).strftime("%Y-%m-%d").tolist()
    except Exception as e:
        msg = f"Error calculating business days: {e}"
        print(msg)
        return {"success": False, "error": msg}
        
    # Filter only missing business days
    missing_bdays = [dt for dt in bdays if dt not in existing_dates]
    
    total_missing = len(missing_bdays)
    print(f"Found {len(bdays)} business days since {start_date_str}.")
    print(f"Already cached: {len(existing_dates)} days.")
    print(f"Missing days to process: {total_missing}")
    
    if total_missing == 0:
        print("All dates are up to date. Nothing to do!")
        return {
            "success": True, 
            "processed": 0, 
            "success_count": 0, 
            "failure_count": 0, 
            "detailed_logs": [],
            "error": None
        }
        
    success_count = 0
    failure_count = 0
    detailed_logs = []
    
    for idx, dt in enumerate(missing_bdays, 1):
        print(f"\n[{idx}/{total_missing}] Processing date: {dt}...")
        try:
            # Call the main update function
            update_ubs_weights(isin, token, dt)
            success_count += 1
            detailed_logs.append(f"{dt}: Success")
        except Exception as e:
            print(f"[{idx}/{total_missing}] Failed for {dt}: {e}")
            failure_count += 1
            detailed_logs.append(f"{dt}: Failed ({e})")
            
        # Optional: Short sleep to avoid hammer API limits
        time.sleep(0.5)
        
    print("\n" + "=" * 60)
    print("CATCH-UP COMPLETE")
    print(f"Success: {success_count} days")
    print(f"Failures: {failure_count} days")
    print("=" * 60)
    
    return {
        "success": True,
        "processed": total_missing,
        "success_count": success_count,
        "failure_count": failure_count,
        "detailed_logs": detailed_logs,
        "error": None
    }

if __name__ == "__main__":
    ISIN = "CH1511403995"
    TOKEN = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJqdGkiOiJmNWJhYzk4NC1jYmQwLTRiNTctYWZhYS1lMGY4NjVlMTg1MWQiLCJpc3MiOiJOZW8gUGxhdGZvcm0gSldUIEF1dGhvcml6YXRpb24gU2VydmljZSIsImF1ZCI6Ii9nZWQtYW1jL2V4dGVybmFsIiwic3ViIjoiVENDNzliMGMwYTU4YzJlNDRiNjhiOWU0YzI5OWU0MTVlYWQiLCJpYXQiOjE3NzYzMjgzNDYsImV4cCI6MTgwNzgzMzYwMH0.RFzsAz4Yc5s2ZZx-VKZyRKnV7J_U7djdpcw5zDYS7rsYh0IozDJi4_MWghGVS-PDCqVV6Dh37zjNL4Vd8yRTlXZtFffjRQ4NtB34xoe29k2VQEC9Vq8zzW_FNv330tMVuOLiSkEblAcUS4V-L65nuXjpF0mmzcKCqL2m_JO5Cm5F5g6sRl73wxoLKH5khg2R4oXsj_ml0fjqc5YoglDayIzM_SiWuWAbNTQj8dwQF--BHiLrWUhIDVi4T5_ub84XTQP8O23B95YXh-OWpoq-Ct-tGQ3i0oiOqinXM0qzWpI3dcw5vCeI6CoUrOFVAP8PrENMxG5BNEJVyKHae9UIMw"
    
    if len(sys.argv) > 1:
        ISIN = sys.argv[1]
    if len(sys.argv) > 2:
        TOKEN = sys.argv[2]
        
    run_catchup(ISIN, TOKEN)
