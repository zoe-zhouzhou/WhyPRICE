import logging

from fastapi import APIRouter, Query, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

from backend.database import get_conn
from backend.polygon.client import fetch_news, search_tickers
from backend.crypto.client import fetch_ohlc as crypto_fetch_ohlc, fetch_ticker_24h
from backend.polygon.client import fetch_ohlc as stock_fetch_ohlc

router = APIRouter()


class AddTickerRequest(BaseModel):
    symbol: str
    name: Optional[str] = None
    asset_type: Optional[str] = "stock"


@router.get("")
def list_tickers():
    """List all tracked tickers."""
    conn = get_conn()
    rows = conn.execute("SELECT * FROM tickers ORDER BY symbol").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/search")
def search(q: str = Query(..., min_length=1)):
    """Fuzzy search tickers via Polygon."""
    # First check local DB
    conn = get_conn()
    local = conn.execute(
        "SELECT symbol, name, sector FROM tickers WHERE symbol LIKE ? OR name LIKE ? LIMIT 10",
        (f"%{q}%", f"%{q}%"),
    ).fetchall()
    conn.close()

    results = [dict(r) for r in local]

    # If few local results, also search Polygon
    if len(results) < 5:
        try:
            remote = search_tickers(q, limit=10)
            seen = {r["symbol"] for r in results}
            for r in remote:
                if r["symbol"] not in seen:
                    results.append(r)
        except Exception:
            logger.debug("Polygon search failed for query=%s", q)

    return results


@router.get("/{symbol}/ohlc")
def get_ohlc(
    symbol: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
    timeframe: Optional[str] = "1d",
):
    """Get OHLC data for a symbol."""
    conn = get_conn()

    query = "SELECT * FROM ohlc WHERE symbol = ? AND timeframe = ?"
    params: list = [symbol.upper(), timeframe or "1d"]

    if start:
        query += " AND date >= ?"
        params.append(start)
    if end:
        query += " AND date <= ?"
        params.append(end)

    query += " ORDER BY date ASC"
    rows = conn.execute(query, params).fetchall()
    conn.close()

    if not rows:
        raise HTTPException(status_code=404, detail=f"No OHLC data for {symbol}")

    return [dict(r) for r in rows]


@router.get("/{symbol}/ticker")
def get_ticker(symbol: str):
    """Get real-time price and 24h stats for a crypto asset."""
    conn = get_conn()
    ticker = conn.execute(
        "SELECT asset_type FROM tickers WHERE symbol = ?", (symbol.upper(),)
    ).fetchone()
    conn.close()

    if not ticker or ticker["asset_type"] != "crypto":
        raise HTTPException(status_code=400, detail=f"{symbol} is not a crypto asset")

    try:
        return fetch_ticker_24h(symbol.upper())
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("")
def add_ticker(req: AddTickerRequest, background_tasks: BackgroundTasks):
    """Add a new ticker and trigger background data fetch."""
    symbol = req.symbol.upper()
    asset_type = req.asset_type or "stock"
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO tickers (symbol, name, asset_type) VALUES (?, ?, ?)",
        (symbol, req.name or symbol, asset_type),
    )
    conn.commit()
    conn.close()

    background_tasks.add_task(_fetch_ticker_data, symbol, asset_type)
    return {"symbol": symbol, "status": "added", "message": "Data fetch started in background"}


def _fetch_ticker_data(symbol: str, asset_type: str = "stock"):
    """Background task to fetch OHLC and news for a ticker."""
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=2 * 366)).isoformat()
    end = today.isoformat()

    try:
        # Fetch OHLC
        if asset_type == "crypto":
            ohlc_rows = crypto_fetch_ohlc(symbol, "1d", start, end)
        else:
            ohlc_rows = stock_fetch_ohlc(symbol, start, end)
        conn = get_conn()
        for row in ohlc_rows:
            conn.execute(
                """INSERT OR IGNORE INTO ohlc
                   (symbol, date, open, high, low, close, volume, vwap, transactions, timeframe)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    symbol,
                    row["date"],
                    row["open"],
                    row["high"],
                    row["low"],
                    row["close"],
                    row["volume"],
                    row["vwap"],
                    row["transactions"],
                    "1d",
                ),
            )
        conn.execute(
            "UPDATE tickers SET last_ohlc_fetch = ? WHERE symbol = ?",
            (end, symbol),
        )
        conn.commit()

        # Fetch news
        import json

        articles = fetch_news(symbol, start, end)
        for art in articles:
            news_id = art.get("id")
            if not news_id:
                continue
            tickers = art.get("tickers") or []
            conn.execute(
                """INSERT OR IGNORE INTO news_raw
                   (id, title, description, publisher, author,
                    published_utc, article_url, amp_url, tickers_json, insights_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    news_id,
                    art.get("title"),
                    art.get("description"),
                    art.get("publisher"),
                    art.get("author"),
                    art.get("published_utc"),
                    art.get("article_url"),
                    art.get("amp_url"),
                    json.dumps(tickers),
                    json.dumps(art.get("insights")) if art.get("insights") else None,
                ),
            )
            for tk in tickers:
                conn.execute(
                    "INSERT OR IGNORE INTO news_ticker (news_id, symbol) VALUES (?, ?)",
                    (news_id, tk),
                )

        conn.execute(
            "UPDATE tickers SET last_news_fetch = ? WHERE symbol = ?",
            (end, symbol),
        )
        conn.commit()
        conn.close()
    except Exception:
        logger.exception("Error fetching data for %s", symbol)
