"""
scratch/test_portfolio_members.py
----------------------------------
Test rapide de fetch_portfolio_members.
Equivalent Python de la formule Excel :
  =@BQL("Members('" & C3 & "';type=PORT)", "Name, ID().Weights", "cols=3;rows=17")
  avec C3 = "U31218729-7"
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.bbg_wrapper import fetch_portfolio_members

PORTFOLIO_ID = "U31218729-7"

print(f"Fetching portfolio members for: {PORTFOLIO_ID} ...")
print()
try:
    df = fetch_portfolio_members(PORTFOLIO_ID)
    if df.empty:
        print("No data returned. Check portfolio ID or Bloomberg connection.")
    else:
        print(f"OK - {len(df)} constituents found:\n")
        print(df.to_string(index=False))
        total_w = df['Weight (%)'].sum()
        print(f"\nTotal weight: {total_w:.4f}%")
except Exception as e:
    print(f"ERROR: {e}")
    import traceback; traceback.print_exc()
