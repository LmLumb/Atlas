from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd


CACHE_PATH = Path(__file__).resolve().parents[1] / "cache" / "official_earnings_cache.json"
NASDAQ_EARNINGS_URL = "https://api.nasdaq.com/api/calendar/earnings"
NASDAQ_SOURCE_URL = "https://www.nasdaq.com/market-activity/earnings"
US_EXCHANGE_CODES = {"US", "UW", "UQ", "UN", "UA", "UR", "UP", "UV"}
CACHE_TTL_HOURS = 12
BLOOMBERG_EARNINGS_FIELDS = ("EARN_ANN_DT", "EXPECTED_REPORT_DT", "ANNOUNCEMENT_DT")


def clean_ticker(ticker: str | None) -> str:
    if not ticker:
        return ""
    clean = str(ticker).strip().upper()
    for suffix in (" EQUITY", " INDEX", " CURNCY"):
        if clean.endswith(suffix):
            clean = clean[: -len(suffix)].strip()
    return clean


def parse_bloomberg_ticker(ticker: str | None) -> dict:
    clean = clean_ticker(ticker)
    parts = clean.split()
    symbol = parts[0] if parts else clean
    exchange_code = parts[1] if len(parts) > 1 else ""
    return {
        "ticker": clean,
        "symbol": symbol.replace("/", "."),
        "exchange_code": exchange_code,
        "is_us": exchange_code in US_EXCHANGE_CODES,
    }


def _month_bounds(today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    start = date(today.year, today.month, 1)
    if today.month == 12:
        end = date(today.year, 12, 31)
    else:
        end = date(today.year, today.month + 1, 1) - timedelta(days=1)
    return start, end


def _cache_key(source: str, day: date) -> str:
    return f"{source}:{day.isoformat()}"


def _load_cache() -> dict:
    if not CACHE_PATH.exists():
        return {}
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(cache: dict) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=True), encoding="utf-8")


def _cache_fresh(entry: dict) -> bool:
    fetched_at = entry.get("fetched_at")
    if not fetched_at:
        return False
    try:
        fetched_dt = datetime.fromisoformat(fetched_at)
    except ValueError:
        return False
    return datetime.utcnow() - fetched_dt < timedelta(hours=CACHE_TTL_HOURS)


def _http_get_json(url: str, params: dict) -> dict:
    query = urllib.parse.urlencode(params)
    req = urllib.request.Request(
        f"{url}?{query}",
        headers={
            "Accept": "application/json, text/plain, */*",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Origin": "https://www.nasdaq.com",
            "Referer": NASDAQ_SOURCE_URL,
        },
    )
    with urllib.request.urlopen(req, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))


def _fetch_nasdaq_day(day: date, cache: dict) -> list[dict]:
    key = _cache_key("nasdaq", day)
    cached = cache.get(key)
    if cached and _cache_fresh(cached):
        return cached.get("rows", [])

    rows: list[dict] = []
    try:
        payload = _http_get_json(NASDAQ_EARNINGS_URL, {"date": day.isoformat()})
        raw_rows = payload.get("data", {}).get("rows") or []
        if isinstance(raw_rows, list):
            rows = raw_rows
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        rows = cached.get("rows", []) if cached else []

    cache[key] = {"fetched_at": datetime.utcnow().isoformat(), "rows": rows}
    return rows


def _parse_event_date(value) -> pd.Timestamp | None:
    if value in (None, "", "N.A.", "N/A"):
        return None
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        return None
    return pd.Timestamp(parsed).normalize()


def _fetch_bloomberg_reference_dates(tickers: list[str]) -> list[dict]:
    if not tickers:
        return []

    try:
        import blpapi
    except Exception:
        return []

    session_options = blpapi.SessionOptions()
    session_options.setServerHost("localhost")
    session_options.setServerPort(8194)
    session = blpapi.Session(session_options)

    try:
        if not session.start():
            return []
        if not session.openService("//blp/refdata"):
            return []

        service = session.getService("//blp/refdata")
        request = service.createRequest("ReferenceDataRequest")
        for ticker in tickers:
            request.getElement("securities").appendValue(ticker)
        for field in BLOOMBERG_EARNINGS_FIELDS:
            request.getElement("fields").appendValue(field)

        session.sendRequest(request)
        rows = []
        while True:
            ev = session.nextEvent(5000)
            for msg in ev:
                if msg.messageType() != "ReferenceDataResponse":
                    continue
                securities = msg.getElement("securityData")
                for i in range(securities.numValues()):
                    sec_data = securities.getValueAsElement(i)
                    security = sec_data.getElementAsString("security")
                    if sec_data.hasElement("securityError"):
                        continue
                    field_data = sec_data.getElement("fieldData")
                    values = {}
                    for field in BLOOMBERG_EARNINGS_FIELDS:
                        if field_data.hasElement(field):
                            try:
                                values[field] = field_data.getElementAsString(field)
                            except Exception:
                                values[field] = str(field_data.getElement(field))
                    rows.append({"ticker": clean_ticker(security), "values": values})
            if ev.eventType() == blpapi.Event.RESPONSE:
                break
        return rows
    except Exception:
        return []
    finally:
        try:
            session.stop()
        except Exception:
            pass


def load_official_earnings_calendar(assets: list[dict], today: date | None = None) -> tuple[pd.DataFrame, dict]:
    """Return official earnings calendar events for portfolio assets.

    Nasdaq is used for US-listed tickers. The function returns a metadata
    dictionary so the UI can show which official sources were queried.
    """
    start, end = _month_bounds(today)
    parsed_assets = [parse_bloomberg_ticker(asset.get("ticker")) for asset in assets if asset.get("ticker")]
    ticker_by_symbol = {asset["symbol"].upper(): asset["ticker"] for asset in parsed_assets if asset["symbol"]}
    us_symbols = {asset["symbol"].upper() for asset in parsed_assets if asset["is_us"]}

    cache = _load_cache()
    events = []
    day = start
    while day <= end:
        if us_symbols:
            for row in _fetch_nasdaq_day(day, cache):
                symbol = str(row.get("symbol", "")).upper()
                if symbol not in us_symbols:
                    continue
                events.append(
                    {
                        "date": pd.to_datetime(day),
                        "ticker": ticker_by_symbol.get(symbol, symbol),
                        "symbol": symbol,
                        "company": row.get("name") or row.get("companyName") or symbol,
                        "title": f"{row.get('name') or symbol} earnings",
                        "time": row.get("time") or row.get("timeNotSupplied") or "",
                        "eps_forecast": row.get("epsForecast") or row.get("epsforecast") or "",
                        "market_cap": row.get("marketCap") or "",
                        "fiscal_quarter": row.get("fiscalQuarterEnding") or "",
                        "source": "Nasdaq",
                        "source_url": NASDAQ_SOURCE_URL,
                    }
                )
        day += timedelta(days=1)

    _save_cache(cache)

    current_month_start = pd.Timestamp(start)
    current_month_end = pd.Timestamp(end)
    uncovered_or_non_us = [
        asset["ticker"]
        for asset in parsed_assets
        if asset["ticker"] and asset["ticker"] not in {event["ticker"] for event in events}
    ]

    for row in _fetch_bloomberg_reference_dates(uncovered_or_non_us):
        event_date = None
        raw_field = ""
        for field in BLOOMBERG_EARNINGS_FIELDS:
            event_date = _parse_event_date(row["values"].get(field))
            if event_date is not None:
                raw_field = field
                break
        if event_date is None or not (current_month_start <= event_date <= current_month_end):
            continue
        events.append(
            {
                "date": event_date,
                "ticker": row["ticker"],
                "symbol": parse_bloomberg_ticker(row["ticker"])["symbol"],
                "company": row["ticker"],
                "title": f"{row['ticker']} earnings",
                "time": "",
                "eps_forecast": "",
                "market_cap": "",
                "fiscal_quarter": raw_field,
                "source": "Bloomberg RefData",
                "source_url": "",
            }
        )

    metadata = {
        "month_start": start,
        "month_end": end,
        "sources": (["Nasdaq"] if us_symbols else []) + (["Bloomberg RefData"] if uncovered_or_non_us else []),
        "covered_symbols": sorted(us_symbols),
        "uncovered_tickers": sorted(
            asset["ticker"]
            for asset in parsed_assets
            if asset["ticker"] not in {event["ticker"] for event in events}
        ),
    }
    df = pd.DataFrame(events)
    if not df.empty:
        df.drop_duplicates(subset=["date", "ticker", "source"], inplace=True)
        df.sort_values(["date", "ticker"], inplace=True)
    return df, metadata
