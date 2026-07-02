from __future__ import annotations

import calendar
from datetime import date

import dash_bootstrap_components as dbc
from dash import Input, Output, callback, dcc, html

from utils.eye_news import load_portfolio_eye_news
from utils.official_earnings import load_official_earnings_calendar


def _clean_ticker(ticker):
    if not ticker:
        return ""
    clean = str(ticker).strip().upper()
    for suffix in (" EQUITY", " INDEX", " CURNCY"):
        if clean.endswith(suffix):
            clean = clean[: -len(suffix)].strip()
    return clean


def _article_item(row):
    published = row["dt"].strftime("%d %b %H:%M")
    summary = row.get("summary") or ""
    return html.Div(
        [
            html.Div(
                [
                    html.Span(row.get("ticker", row.get("company", "")), className="badge bg-light text-dark border me-2"),
                    html.Span(row.get("source", ""), className="text-muted small"),
                    html.Span(published, className="text-muted small ms-auto"),
                ],
                className="d-flex align-items-center mb-1",
            ),
            html.A(
                row.get("title", "Untitled"),
                href=row.get("link") or "#",
                target="_blank",
                className="fw-bold text-dark text-decoration-none",
                style={"fontSize": "13px", "lineHeight": "1.25"},
            ),
            html.Div(
                summary[:170] + "..." if len(summary) > 170 else summary,
                className="text-muted small mt-1",
                style={"lineHeight": "1.35"},
            ),
        ],
        className="border-bottom py-3",
    )


def _empty_state(text):
    return html.Div(text, className="text-muted text-center py-4 small")


def _calendar_cell(day, events_by_day):
    if day == 0:
        return html.Td("", className="ptf-news-calendar-empty")

    events = events_by_day.get(day, [])
    is_today = day == date.today().day
    cell_class = "ptf-news-calendar-day ptf-news-calendar-today" if is_today else "ptf-news-calendar-day"
    content = [
        html.Div(str(day), className="fw-bold small mb-1"),
        html.Div(
            [
                html.Div(
                    event.get("ticker", ""),
                    title=event.get("title", ""),
                    className="ptf-news-calendar-chip",
                )
                for event in events[:3]
            ]
        ),
        html.Div(f"+{len(events) - 3}", className="text-muted small") if len(events) > 3 else None,
    ]

    source_url = next((event.get("source_url") for event in events if event.get("source_url")), None)
    if source_url:
        content = html.A(
            content,
            href=source_url,
            target="_blank",
            className="ptf-news-calendar-link",
            title="Open official earnings source",
        )

    return html.Td(
        content,
        className=cell_class,
    )


def _build_earnings_calendar(earnings_df):
    today = date.today()
    month_name = today.strftime("%B %Y")
    events_by_day = {}
    if not earnings_df.empty:
        for _, row in earnings_df.iterrows():
            events_by_day.setdefault(row["date"].day, []).append(row.to_dict())

    weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(today.year, today.month)
    table = html.Table(
        [
            html.Thead(html.Tr([html.Th(d, className="text-muted small text-center") for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")])),
            html.Tbody([html.Tr([_calendar_cell(day, events_by_day) for day in week]) for week in weeks]),
        ],
        className="w-100 ptf-news-calendar",
    )

    return html.Div(
        [
            html.Div(month_name, className="fw-bold text-dark mb-3"),
            table,
            _empty_state("No official earnings date found for this month.") if earnings_df.empty else None,
        ]
    )


def _portfolio_tickers(store_data):
    if not store_data or "metadata" not in store_data:
        return [], []
    assets = store_data.get("metadata", {}).get("valid_assets", [])
    tickers = [_clean_ticker(asset.get("ticker")) for asset in assets if asset.get("ticker")]
    return assets, [ticker for ticker in tickers if ticker]


@callback(
    [
        Output("ptf-news-source-filter", "options"),
        Output("ptf-news-source-filter", "value"),
    ],
    [
        Input("ptf-news-company-filter", "value"),
        Input("full-data-store", "data"),
    ],
)
def update_news_source_options(selected_tickers, store_data):
    _assets, tickers = _portfolio_tickers(store_data)
    selected = [_clean_ticker(ticker) for ticker in (selected_tickers or [])]
    news_df = load_portfolio_eye_news(tickers, selected_tickers=selected or None)
    if news_df.empty:
        return [], []

    sources = sorted(source for source in news_df["source"].dropna().unique() if source)
    options = [{"label": source, "value": source} for source in sources]
    reuters_sources = [source for source in sources if "reuters" in source.lower()]
    return options, reuters_sources or []


@callback(
    [
        Output("ptf-news-list-container", "children"),
        Output("ptf-earnings-calendar-container", "children"),
    ],
    [
        Input("ptf-news-company-filter", "value"),
        Input("ptf-news-source-filter", "value"),
        Input("full-data-store", "data"),
    ],
)
def update_portfolio_news(selected_tickers, selected_sources, store_data):
    if not store_data or "metadata" not in store_data:
        empty = _empty_state("Run a backtest to load portfolio news.")
        return empty, empty

    assets, tickers = _portfolio_tickers(store_data)
    selected = [_clean_ticker(ticker) for ticker in (selected_tickers or [])]
    selected_assets = [
        asset for asset in assets
        if not selected or _clean_ticker(asset.get("ticker")) in selected
    ]

    news_df = load_portfolio_eye_news(
        tickers,
        selected_tickers=selected or None,
        selected_sources=selected_sources or None,
        limit=1000 if selected_sources else 240,
    )
    earnings_df, _metadata = load_official_earnings_calendar(selected_assets or assets)
    earnings_calendar = _build_earnings_calendar(earnings_df)

    if news_df.empty:
        empty = _empty_state("No Eye news found for the selected portfolio companies.")
        return empty, earnings_calendar

    articles = [_article_item(row) for _, row in news_df.head(60).iterrows()]
    return html.Div(articles, style={"maxHeight": "560px", "overflowY": "auto"}), earnings_calendar
