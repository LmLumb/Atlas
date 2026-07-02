import sys
import os
from datetime import datetime, timedelta

# Ajouter le chemin du projet pour pouvoir importer utils
sys.path.append(os.path.abspath('.'))

from utils.bbg_wrapper import fetch_bbg_history

try:
    # On essaie d'appeler le prix d'Apple sur les 5 derniers jours
    tickers = ["AAPL US Equity"]
    fields = ["PX_LAST"]
    start_date = (datetime.now() - timedelta(days=5)).strftime('%Y-%m-%d')
    end_date = datetime.now().strftime('%Y-%m-%d')
    
    print(f"Tentative d'appel Bloomberg pour {tickers} du {start_date} au {end_date}...")
    
    df = fetch_bbg_history(tickers, fields, start_date, end_date)
    
    print("\nRéponse reçue de Bloomberg :")
    if df.empty:
        print("Le DataFrame est vide (aucune donnée renvoyée).")
    else:
        print(df.to_string())
        
except Exception as e:
    print(f"\nErreur lors de l'appel : {e}")
