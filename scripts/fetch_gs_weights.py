"""
scripts/fetch_gs_weights.py
----------------------------
Fetches Goldman Sachs portfolio weights (and optionally NAV) from Bloomberg BQL
and stores them in dynamic_basket_weights.

Replaces the Excel formula:
    =@BQL("Members('<isin>';type=PORT)", "Name, ID().Weights")

Run daily in the morning (after Bloomberg terminal is open).
Usage:
    python scripts/fetch_gs_weights.py                      # all GS baskets in DB
    python scripts/fetch_gs_weights.py U31218729-7          # specific portfolio ID
    python scripts/fetch_gs_weights.py U31218729-7 2026-06-01  # specific date override
"""

import sys
import os
from datetime import date, timedelta, datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analysis import save_dynamic_weights, _get_connection, compute_and_save_missing_prices

LOG_FILE = r"C:\Users\AndreaPoli\pyproject\BT\scripts\gs_weights_log.txt"


# ── Logging ──────────────────────────────────────────────────────────────────

def _log(level: str, run_date: str, msg: str):
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} ¦ {level} ¦ {run_date} ¦ {msg}\n")
    except Exception as e:
        print(f"Failed to write log: {e}")

def log_ok(run_date: str, msg: str = ""):
    _log("OK", run_date, msg)

def log_error(run_date: str, msg: str):
    _log("NOT OK", run_date, msg)


# ── Date helpers ─────────────────────────────────────────────────────────────

def last_business_day(d: date | None = None) -> str:
    """Returns the last business day (excluding today) as YYYY-MM-DD."""
    if d is None:
        d = date.today() - timedelta(days=1)
    if d.weekday() == 5:   # Saturday → Friday
        d -= timedelta(days=1)
    elif d.weekday() == 6: # Sunday → Friday
        d -= timedelta(days=2)
    return d.strftime("%Y-%m-%d")


# ── Bloomberg BQL fetch ───────────────────────────────────────────────────────

def fetch_portfolio_members_bbg(portfolio_id: str) -> list[dict]:
    """
    Queries Bloomberg BQL for portfolio members.
    Returns a list of dicts with keys: ticker (BBG), weight (decimal 0–1).

    BQL expression:
        get(Name, ID().Weights) for(Members('<portfolio_id>', type=PORT))

    Note: ID().Weights are returned as % of portfolio value (e.g. 7.72 = 7.72%).
    We normalize to decimal (÷ 100) to match save_dynamic_weights expectations.
    """
    import blpapi
    import json

    HOST, PORT = "localhost", 8194

    session_options = blpapi.SessionOptions()
    session_options.setServerHost(HOST)
    session_options.setServerPort(PORT)

    session = blpapi.Session(session_options)
    if not session.start():
        raise RuntimeError("Failed to start Bloomberg session")

    if not session.openService("//blp/bqlsvc"):
        session.stop()
        raise RuntimeError("Failed to open //blp/bqlsvc")

    svc = session.getService("//blp/bqlsvc")
    request = svc.createRequest("sendQuery")
    bql_expr = f"get(Name, ID().Weights) for(Members('{portfolio_id}', type=PORT))"
    request.set("expression", bql_expr)
    session.sendRequest(request)

    raw_json = None
    while True:
        ev = session.nextEvent(5000)
        for msg in ev:
            if msg.messageType() == "result":
                msg_str = str(msg)
                marker = 'result = "'
                idx = msg_str.find(marker)
                if idx != -1:
                    json_str = msg_str[idx + len(marker):]
                    if json_str.endswith('"\n') or json_str.endswith('"'):
                        json_str = json_str.rstrip().rstrip('"')
                    raw_json = json_str.replace('\\"', '"')
        if ev.eventType() == blpapi.Event.RESPONSE:
            break

    session.stop()

    if not raw_json:
        raise RuntimeError("No BQL response received from Bloomberg")

    data = json.loads(raw_json)

    exceptions = data.get("responseExceptions", [])
    if exceptions:
        raise RuntimeError(f"BQL error: {exceptions[0].get('message', 'Unknown error')}")

    results = data.get("results", {})
    if not results:
        return []

    name_field   = results.get("Name", {})
    weight_field = results.get("ID().Weights", {})

    tickers = name_field.get("idColumn",      {}).get("values", [])
    weights = weight_field.get("valuesColumn", {}).get("values", [])

    n = min(len(tickers), len(weights))
    members = []
    for i in range(n):
        w_raw = weights[i]
        if w_raw is None:
            continue
        members.append({
            "ticker": tickers[i],
            "weight": float(w_raw) / 100.0,  # % → decimal (e.g. 7.72 → 0.0772)
        })

    return members


# ── Core update logic ─────────────────────────────────────────────────────────

def update_gs_weights(portfolio_id: str, v_date: str | None = None):
    """
    Fetches and stores weights for a single Goldman Sachs portfolio.
    portfolio_id: Bloomberg AIM portfolio ID (e.g. 'U31218729-7') = ISIN field in DB.
    v_date: valuation date as YYYY-MM-DD (defaults to last business day).
    """
    v_date = v_date or last_business_day()

    try:
        # 1. Find the basket in the DB
        conn = _get_connection()
        row = conn.execute(
            """
            SELECT b.id FROM baskets b
            JOIN issuers i ON b.issuer_id = i.id
            WHERE b.isin = ? AND b.is_dynamic = 1 AND b.is_deleted = 0 AND i.name = 'Goldman Sachs'
            """,
            (portfolio_id,)
        ).fetchone()
        conn.close()

        if not row:
            msg = f"No dynamic GS basket found for portfolio ID '{portfolio_id}'"
            print(f"[GS] {msg}")
            log_error(v_date, msg)
            return

        basket_id = row[0]
        print(f"[GS] Fetching weights for basket_id={basket_id}, portfolio={portfolio_id}, date={v_date}")

        # 2. Fetch from Bloomberg
        members = fetch_portfolio_members_bbg(portfolio_id)

        if not members:
            msg = f"No members returned from Bloomberg for '{portfolio_id}'"
            print(f"[GS] {msg}")
            log_error(v_date, msg)
            return

        # 3. Save to DB
        save_dynamic_weights(basket_id, v_date, members)

        # 4. Compute and save dynamic price
        try:
            compute_and_save_missing_prices(basket_id)
            print(f"[GS] Successfully computed and updated prices for basket {basket_id}.")
        except Exception as pe:
            print(f"[GS] Warning: Failed to compute/update prices for basket {basket_id}: {pe}")

        msg = f"Saved {len(members)} constituents for basket {basket_id} on {v_date}"
        print(f"[GS] {msg}")
        log_ok(v_date, msg)

    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"[GS] Error for {portfolio_id}: {e}")
        log_error(v_date or last_business_day(), str(e))


def update_all_gs_baskets(v_date: str | None = None):
    """Fetches weights for ALL Goldman Sachs dynamic baskets in the DB."""
    v_date = v_date or last_business_day()

    conn = _get_connection()
    rows = conn.execute(
        """
        SELECT DISTINCT b.isin FROM baskets b
        JOIN issuers i ON b.issuer_id = i.id
        WHERE b.is_dynamic = 1 AND b.is_deleted = 0 AND i.name = 'Goldman Sachs' AND b.isin IS NOT NULL AND b.isin != ''
        """
    ).fetchall()
    conn.close()

    if not rows:
        print("[GS] No Goldman Sachs dynamic baskets found in DB.")
        return

    for (isin,) in rows:
        update_gs_weights(isin, v_date)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) > 1:
        # Specific portfolio ID provided
        portfolio_id = sys.argv[1]
        v_date = sys.argv[2] if len(sys.argv) > 2 else None
        update_gs_weights(portfolio_id, v_date)
    else:
        # Default: update all GS baskets
        update_all_gs_baskets()
