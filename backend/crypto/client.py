"""Kraken public API client for crypto OHLC data.

No API key required. No geo-restrictions.
Rate limit: ~1 req/sec for public endpoints.

Kraken interval codes (minutes):
  1440 = 1 day, 240 = 4 hours, 10080 = 1 week
"""

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

BASE = "https://api.kraken.com/0/public"

TIMEFRAME_TO_INTERVAL = {
    "1d": 1440,
    "4h": 240,
    "1w": 10080,
}

# Kraken symbol mapping: our symbol → Kraken pair
SYMBOL_MAP = {
    "BTC": "XBTUSD",
}

KLINES_LIMIT = 720  # max candles per Kraken request


def http_get(
    url: str,
    params: Optional[Dict[str, Any]] = None,
    max_retries: int = 5,
    backoff: float = 2.0,
) -> requests.Response:
    """HTTP GET with exponential backoff."""
    for i in range(max_retries):
        try:
            resp = requests.get(url, params=params or {}, timeout=30)
        except requests.RequestException:
            time.sleep(backoff**i)
            if i == max_retries - 1:
                raise
            continue

        if resp.status_code == 429:
            wait = float(resp.headers.get("Retry-After", min(backoff**i + 1.0, 60.0)))
            time.sleep(wait)
            if i == max_retries - 1:
                resp.raise_for_status()
            continue

        if 500 <= resp.status_code < 600:
            time.sleep(min(backoff**i + 1.0, 60.0))
            if i == max_retries - 1:
                resp.raise_for_status()
            continue

        resp.raise_for_status()
        return resp
    raise RuntimeError("Unreachable")


def _to_pair(symbol: str) -> str:
    """Convert our symbol (e.g. 'BTC') to Kraken pair (e.g. 'XBTUSD')."""
    return SYMBOL_MAP.get(symbol.upper(), f"X{symbol.upper()}USD")


def fetch_ohlc(
    symbol: str,
    timeframe: str,
    start: str,
    end: str,
) -> List[Dict[str, Any]]:
    """Fetch OHLC candlestick data from Kraken.

    Args:
        symbol: e.g. "BTC"
        timeframe: "1d", "4h", or "1w"
        start: ISO date string "YYYY-MM-DD"
        end: ISO date string "YYYY-MM-DD"

    Returns:
        List of dicts with keys: date, open, high, low, close, volume, vwap, transactions
    """
    pair = _to_pair(symbol)
    interval = TIMEFRAME_TO_INTERVAL.get(timeframe, 1440)

    start_ts = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
    end_ts = int(
        datetime.fromisoformat(end).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc).timestamp()
    )

    all_rows: List[Dict[str, Any]] = []
    since = start_ts

    while True:
        params = {"pair": pair, "interval": interval, "since": since}
        resp = http_get(f"{BASE}/OHLC", params=params)
        data = resp.json()

        if data.get("error"):
            raise RuntimeError(f"Kraken error: {data['error']}")

        result = data.get("result", {})
        pair_key = next((k for k in result if k != "last"), None)
        if not pair_key:
            break

        candles = result[pair_key]
        last_ts = int(result.get("last", 0))

        # Kraken format: [time, open, high, low, close, vwap, volume, count]
        # Last candle is the current (incomplete) one — skip it
        for c in candles[:-1]:
            ts = int(c[0])
            if ts > end_ts:
                break

            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            date_str = dt.date().isoformat() if timeframe == "1d" else dt.isoformat()

            all_rows.append(
                {
                    "date": date_str,
                    "open": float(c[1]),
                    "high": float(c[2]),
                    "low": float(c[3]),
                    "close": float(c[4]),
                    "vwap": float(c[5]),
                    "volume": float(c[6]),
                    "transactions": int(c[7]),
                }
            )

        if len(candles) < KLINES_LIMIT or last_ts >= end_ts:
            break

        since = last_ts
        time.sleep(0.5)

    return [r for r in all_rows if r["date"] >= start]


def fetch_ticker_24h(symbol: str) -> Dict[str, Any]:
    """Fetch 24-hour price statistics from Kraken.

    Returns dict with: price, change, change_pct, high, low, volume
    """
    pair = _to_pair(symbol)
    resp = http_get(f"{BASE}/Ticker", params={"pair": pair})
    data = resp.json()

    if data.get("error"):
        raise RuntimeError(f"Kraken error: {data['error']}")

    result = data["result"]
    pair_key = next(iter(result))
    t = result[pair_key]

    price = float(t["c"][0])
    open_today = float(t["o"])
    change = price - open_today
    change_pct = (change / open_today * 100) if open_today else 0.0

    return {
        "price": price,
        "change": change,
        "change_pct": change_pct,
        "high": float(t["h"][1]),   # 24h high
        "low": float(t["l"][1]),    # 24h low
        "volume": float(t["v"][1]), # 24h volume
    }
