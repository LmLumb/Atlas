from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


EYE_DB_PATH = Path(__file__).resolve().parents[2] / "eye" / "news.db"
EYE_TABLES = ("news_ava_amc", "news_ava_comp", "news_ava")


def _clean_ticker(ticker: str | None) -> str:
    if not ticker:
        return ""
    clean = str(ticker).strip().upper()
    for suffix in (" EQUITY", " INDEX", " CURNCY"):
        if clean.endswith(suffix):
            clean = clean[: -len(suffix)].strip()
    return clean


def _company_variants(ticker: str) -> set[str]:
    clean = _clean_ticker(ticker)
    if not clean:
        return set()
    return {
        clean,
        f"{clean} Equity",
        f"{clean} EQUITY",
        clean.title(),
        f"{clean.title()} Equity",
    }


def load_portfolio_eye_news(
    tickers: list[str],
    selected_tickers: list[str] | None = None,
    selected_sources: list[str] | None = None,
    limit: int = 240,
) -> pd.DataFrame:
    """Load company news from the sibling Eye app database for portfolio tickers."""
    active_tickers = selected_tickers or tickers
    ticker_lookup = {}
    variants = []
    for ticker in active_tickers:
        clean = _clean_ticker(ticker)
        for variant in _company_variants(ticker):
            variants.append(variant)
            ticker_lookup[variant.upper()] = clean

    if not EYE_DB_PATH.exists() or not variants:
        return pd.DataFrame(columns=["id", "company", "ticker", "source", "title", "link", "published", "summary", "dt"])

    placeholders = ",".join(["?"] * len(variants))
    source_clause = ""
    source_params: list[str] = []
    if selected_sources:
        source_placeholders = ",".join(["?"] * len(selected_sources))
        source_clause = f" AND source IN ({source_placeholders})"
        source_params = list(selected_sources)

    queries = []
    params: list[str | int] = []
    for table in EYE_TABLES:
        queries.append(
            f"""
            SELECT id, company, source, title, link, published, summary, image_url, '{table}' AS source_table
            FROM {table}
            WHERE company IN ({placeholders}){source_clause}
            """
        )
        params.extend(variants)
        params.extend(source_params)

    query = " UNION ALL ".join(queries) + " ORDER BY published DESC LIMIT ?"
    params.append(limit)

    with sqlite3.connect(EYE_DB_PATH) as conn:
        df = pd.read_sql_query(query, conn, params=params)

    if df.empty:
        return df

    df.fillna({"title": "", "summary": "", "source": "", "company": "", "link": ""}, inplace=True)
    df["dt"] = pd.to_datetime(df["published"], errors="coerce", utc=True, format="mixed")
    df = df[df["dt"].notna()].copy()
    df["dt"] = df["dt"].dt.tz_convert(None)
    df["ticker"] = df["company"].str.upper().map(ticker_lookup).fillna(df["company"])
    df.drop_duplicates(subset=["id", "company"], inplace=True)
    df.sort_values("dt", ascending=False, inplace=True)
    return df
