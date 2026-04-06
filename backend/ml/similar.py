"""Find historically similar trading days using news sentiment + price features.

No XGBoost or scikit-learn dependency. Features are built directly from
the database: news sentiment ratios, article counts, and price returns.
"""

from __future__ import annotations

import numpy as np

from backend.database import get_conn


# Features used for cosine similarity (must exist in the per-day query below)
FEATURE_COLS = [
    "n_articles",
    "positive_ratio",
    "negative_ratio",
    "neutral_ratio",
    "sentiment_score",   # weighted: +1 bullish, -1 bearish, 0 neutral
    "ret_1d",
    "ret_3d",
    "ret_5d",
    "volatility_5d",
]


def _build_daily_features(symbol: str) -> list[dict]:
    """Build per-day feature vectors directly from the DB (no ML dependency)."""
    conn = get_conn()

    # News sentiment per aligned trade day
    news_rows = conn.execute(
        """
        SELECT
            na.trade_date,
            COUNT(*) AS n_articles,
            SUM(CASE WHEN l1.sentiment = 'positive' THEN 1 ELSE 0 END) AS n_pos,
            SUM(CASE WHEN l1.sentiment = 'negative' THEN 1 ELSE 0 END) AS n_neg,
            SUM(CASE WHEN l1.sentiment = 'neutral'  THEN 1 ELSE 0 END) AS n_neu
        FROM news_aligned na
        JOIN layer1_results l1 ON na.news_id = l1.news_id AND l1.symbol = na.symbol
        WHERE na.symbol = ?
          AND l1.relevance IN ('y', 'relevant')
        GROUP BY na.trade_date
        """,
        (symbol,),
    ).fetchall()

    # OHLC for price returns
    ohlc_rows = conn.execute(
        "SELECT date, close FROM ohlc WHERE symbol = ? ORDER BY date",
        (symbol,),
    ).fetchall()
    conn.close()

    closes = {r["date"]: r["close"] for r in ohlc_rows}
    dates_sorted = [r["date"] for r in ohlc_rows]

    def _ret(d: str, fwd: int) -> float | None:
        if d not in dates_sorted:
            return None
        idx = dates_sorted.index(d)
        if idx < fwd or idx < 5:
            return None
        c0 = closes[dates_sorted[idx - fwd]]
        c1 = closes[d]
        return (c1 / c0 - 1) if c0 else None

    def _vol5(d: str) -> float | None:
        if d not in dates_sorted:
            return None
        idx = dates_sorted.index(d)
        if idx < 5:
            return None
        rets = []
        for i in range(idx - 4, idx + 1):
            if i > 0:
                c0 = closes[dates_sorted[i - 1]]
                c1 = closes[dates_sorted[i]]
                if c0:
                    rets.append(c1 / c0 - 1)
        return float(np.std(rets)) if len(rets) >= 4 else None

    rows = []
    for r in news_rows:
        d = r["trade_date"]
        n = r["n_articles"] or 0
        n_pos = r["n_pos"] or 0
        n_neg = r["n_neg"] or 0
        n_neu = r["n_neu"] or 0

        rows.append({
            "date": d,
            "n_articles": float(n),
            "positive_ratio": n_pos / n if n else 0.0,
            "negative_ratio": n_neg / n if n else 0.0,
            "neutral_ratio":  n_neu / n if n else 0.0,
            "sentiment_score": (n_pos - n_neg) / n if n else 0.0,
            "ret_1d":      _ret(d, 1)  or 0.0,
            "ret_3d":      _ret(d, 3)  or 0.0,
            "ret_5d":      _ret(d, 5)  or 0.0,
            "volatility_5d": _vol5(d) or 0.0,
        })

    return rows


def find_similar_days(symbol: str, date: str, top_k: int = 10) -> dict:
    """Find historically similar trading days using cosine similarity."""
    rows = _build_daily_features(symbol)
    if not rows:
        return {"error": f"No feature data for {symbol}"}

    dates = [r["date"] for r in rows]

    # Find target index — exact match or nearest date
    if date in dates:
        target_idx = dates.index(date)
    else:
        target_date_ts = np.datetime64(date)
        diffs = [abs(np.datetime64(d) - target_date_ts) for d in dates]
        target_idx = int(np.argmin(diffs))

    target_date_str = dates[target_idx]

    # Build feature matrix
    X = np.array([[r[col] for col in FEATURE_COLS] for r in rows], dtype=np.float64)
    np.nan_to_num(X, copy=False)

    # Z-score normalise
    mean = X.mean(axis=0)
    std  = X.std(axis=0)
    std[std < 1e-10] = 1.0
    X_norm = (X - mean) / std

    target_vec = X_norm[target_idx]
    target_norm = np.linalg.norm(target_vec) or 1.0

    norms = np.linalg.norm(X_norm, axis=1)
    norms[norms < 1e-10] = 1.0
    similarities = X_norm @ target_vec / (norms * target_norm)

    # Exclude target ± 5 days
    for i in range(max(0, target_idx - 5), min(len(rows), target_idx + 6)):
        similarities[i] = -999.0

    top_indices = np.argsort(similarities)[::-1][:top_k]

    # Fetch news titles for context
    conn = get_conn()
    news_rows = conn.execute(
        """SELECT na.trade_date, nr.title, l1.sentiment
           FROM news_aligned na
           JOIN news_raw nr ON na.news_id = nr.id
           LEFT JOIN layer1_results l1 ON na.news_id = l1.news_id AND l1.symbol = ?
           WHERE na.symbol = ?
           ORDER BY na.trade_date, na.published_utc DESC""",
        (symbol, symbol),
    ).fetchall()

    ohlc_rows = conn.execute(
        "SELECT date, close FROM ohlc WHERE symbol = ? ORDER BY date",
        (symbol,),
    ).fetchall()
    conn.close()

    news_by_date: dict[str, list[dict]] = {}
    for r in news_rows:
        d = r["trade_date"]
        if d not in news_by_date:
            news_by_date[d] = []
        news_by_date[d].append({"title": (r["title"] or "")[:100], "sentiment": r["sentiment"]})

    closes = {r["date"]: r["close"] for r in ohlc_rows}
    dates_ohlc = [r["date"] for r in ohlc_rows]

    def _fwd_ret(d: str, fwd: int) -> float | None:
        if d not in dates_ohlc:
            return None
        idx = dates_ohlc.index(d)
        if idx + fwd >= len(dates_ohlc):
            return None
        c0 = closes[d]
        c1 = closes[dates_ohlc[idx + fwd]]
        return round((c1 / c0 - 1) * 100, 2) if c0 else None

    target_row = rows[target_idx]
    target_features = {col: round(target_row[col], 4) for col in FEATURE_COLS}
    target_features["ret_t1_actual"] = _fwd_ret(target_date_str, 1)
    target_features["ret_t5_actual"] = _fwd_ret(target_date_str, 5)
    target_features["news"] = news_by_date.get(target_date_str, [])[:5]

    similar = []
    up_t1, up_t5, valid_t1, valid_t5 = 0, 0, 0, 0

    for idx in top_indices:
        d = rows[idx]["date"]
        ret_t1 = _fwd_ret(d, 1)
        ret_t5 = _fwd_ret(d, 5)
        if ret_t1 is not None:
            valid_t1 += 1
            if ret_t1 > 0:
                up_t1 += 1
        if ret_t5 is not None:
            valid_t5 += 1
            if ret_t5 > 0:
                up_t5 += 1

        similar.append({
            "date": d,
            "similarity": round(float(similarities[idx]), 4),
            "sentiment_score": round(rows[idx]["sentiment_score"], 4),
            "n_articles": int(rows[idx]["n_articles"]),
            "ret_1d": round(rows[idx]["ret_1d"] * 100, 2),
            "ret_t1_after": ret_t1,
            "ret_t5_after": ret_t5,
            "news": news_by_date.get(d, [])[:5],
        })

    avg_t1 = float(np.mean([s["ret_t1_after"] for s in similar if s["ret_t1_after"] is not None])) if valid_t1 else None
    avg_t5 = float(np.mean([s["ret_t5_after"] for s in similar if s["ret_t5_after"] is not None])) if valid_t5 else None

    return {
        "symbol": symbol,
        "target_date": target_date_str,
        "target_features": target_features,
        "similar_days": similar,
        "stats": {
            "up_ratio_t1": round(up_t1 / valid_t1, 2) if valid_t1 else None,
            "up_ratio_t5": round(up_t5 / valid_t5, 2) if valid_t5 else None,
            "avg_ret_t1":  round(avg_t1, 2) if avg_t1 is not None else None,
            "avg_ret_t5":  round(avg_t5, 2) if avg_t5 is not None else None,
            "count": len(similar),
        },
    }
