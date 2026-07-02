"""
scripts/catchup_gs_prices.py
----------------------------
Imports historical prices from PureImpact, PureOpportunity, and PureVision Excel files,
saves them to dynamic_basket_prices in the database, and computes any subsequent missing prices
based on daily dynamic weights and constituent performance.
"""

import os
import sys
import pandas as pd
import sqlite3

# Add parent directory to path to import from analysis
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from analysis import _get_connection, compute_and_save_missing_prices

EXCEL_FOLDER = r"C:\Users\AndreaPoli\pyproject\Strava\ressources"

# Mapping Excel files to database basket IDs and names
MAPPING = {
    "PureImpact.xlsx": [(13, "Pure Impact GS")],
    "PureOpportunity.xlsx": [(11, "Pure Opportunity"), (15, "Pure Opportunity GS")],
    "PureVision.xlsx": [(14, "Pure Vision GS")]
}

def run_catchup():
    conn = _get_connection()
    cursor = conn.cursor()
    
    if not os.path.exists(EXCEL_FOLDER):
        print(f"Error: Excel resources folder not found at {EXCEL_FOLDER}")
        return
        
    print("Starting Excel price import...")
    for filename, targets in MAPPING.items():
        path = os.path.join(EXCEL_FOLDER, filename)
        if not os.path.exists(path):
            print(f"Warning: File {filename} not found at {path}. Skipping.")
            continue
            
        print(f"Processing {filename}...")
        df = pd.read_excel(path, header=None)
        
        # Column 0: Date, Column 1: Price/NAV
        df[0] = pd.to_datetime(df[0]).dt.strftime('%Y-%m-%d')
        df[1] = pd.to_numeric(df[1], errors='coerce')
        df = df.dropna()
        
        print(f"Loaded {len(df)} price points from {filename}")
        
        for basket_id, name in targets:
            # Clear existing prices to ensure clean state
            cursor.execute("DELETE FROM dynamic_basket_prices WHERE basket_id = ?", (basket_id,))
            
            data_to_insert = [(basket_id, r[0], float(r[1])) for _, r in df.iterrows()]
            cursor.executemany(
                "INSERT OR REPLACE INTO dynamic_basket_prices (basket_id, date, price) VALUES (?, ?, ?)", 
                data_to_insert
            )
            print(f"  -> Saved {len(data_to_insert)} prices for basket {basket_id} ({name})")
            
    conn.commit()
    conn.close()
    print("Excel price import complete.\n")
    
    print("Computing and updating missing prices post Excel data...")
    # List of GS baskets
    gs_basket_ids = [11, 13, 14, 15]
    for b_id in gs_basket_ids:
        try:
            compute_and_save_missing_prices(b_id)
            print(f"Successfully caught up prices for basket {b_id}.")
        except Exception as e:
            print(f"Error computing prices for basket {b_id}: {e}")
            
    print("\nCatchup process completed successfully!")

if __name__ == "__main__":
    run_catchup()
