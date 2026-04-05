"""
Layer 3: AI Forward Analysis
Generates a market summary and forward-looking event scenarios based on recent news.
Results are cached per symbol for 24 hours.
"""
import json
import logging
from datetime import datetime, timezone, timedelta

from backend.pipeline.ai_client import chat as ai_chat
from backend.database import get_conn

logger = logging.getLogger(__name__)

CACHE_HOURS = 24


def _get_recent_news(symbol: str, days: int = 14) -> list[dict]:
    """Fetch recent relevant news with layer1 analysis for context."""
    conn = get_conn()
    since = (datetime.now(timezone.utc).date() - timedelta(days=days)).isoformat()
    rows = conn.execute(
        """
        SELECT nr.id as news_id, nr.title, nr.article_url, nr.published_utc,
               l1.sentiment, l1.key_discussion, l1.reason_growth, l1.reason_decrease,
               na.trade_date, na.ret_t1, na.ret_t5
        FROM news_ticker nt
        JOIN news_raw nr ON nr.id = nt.news_id
        JOIN layer1_results l1 ON l1.news_id = nt.news_id AND l1.symbol = nt.symbol
        LEFT JOIN news_aligned na ON na.news_id = nt.news_id AND na.symbol = nt.symbol
        WHERE nt.symbol = ?
          AND l1.relevance IN ('y', 'relevant')
          AND nr.published_utc >= ?
        ORDER BY nr.published_utc DESC
        LIMIT 30
        """,
        (symbol.upper(), since),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _get_cached(symbol: str) -> dict | None:
    conn = get_conn()
    row = conn.execute(
        "SELECT summary, forward_events, key_topics, impact_news, generated_at "
        "FROM layer3_results WHERE symbol = ?",
        (symbol.upper(),),
    ).fetchone()
    conn.close()
    if not row:
        return None
    generated_at = datetime.fromisoformat(row["generated_at"])
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - generated_at
    if age.total_seconds() > CACHE_HOURS * 3600:
        return None
    return {
        "summary": row["summary"],
        "forward_events": json.loads(row["forward_events"] or "[]"),
        "key_topics": json.loads(row["key_topics"] or "[]"),
        "impact_news": json.loads(row["impact_news"] or "[]"),
        "generated_at": row["generated_at"],
        "cached": True,
    }


def _save_cache(symbol: str, result: dict):
    conn = get_conn()
    conn.execute(
        """
        INSERT OR REPLACE INTO layer3_results
            (symbol, summary, forward_events, key_topics, impact_news, generated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            symbol.upper(),
            result["summary"],
            json.dumps(result["forward_events"], ensure_ascii=False),
            json.dumps(result["key_topics"], ensure_ascii=False),
            json.dumps(result["impact_news"], ensure_ascii=False),
            result["generated_at"],
        ),
    )
    conn.commit()
    conn.close()


def run_layer3(symbol: str, force: bool = False) -> dict:
    """
    Generate AI forward analysis for a symbol.
    Cached for CACHE_HOURS hours unless force=True.
    """
    if not force:
        cached = _get_cached(symbol)
        if cached:
            return cached

    articles = _get_recent_news(symbol, days=14)

    if not articles:
        return {
            "summary": "Not enough recent news to generate analysis.",
            "forward_events": [],
            "key_topics": [],
            "impact_news": [],
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "cached": False,
        }

    # Build news context for prompt
    news_lines = []
    for i, a in enumerate(articles[:20], 1):
        sentiment_label = {
            "positive": "BULLISH",
            "negative": "BEARISH",
            "neutral": "NEUTRAL",
        }.get(a.get("sentiment", ""), "NEUTRAL")
        discussion = a.get("key_discussion") or a.get("title") or ""
        date_str = (a.get("published_utc") or "")[:10]
        news_lines.append(f"{i}. [{date_str}] [{sentiment_label}] {discussion[:250]}")

    news_text = "\n".join(news_lines)
    today = datetime.now(timezone.utc).date().isoformat()

    prompt = f"""You are a crypto market analyst. Today is {today}.

Recent relevant {symbol} news ({len(articles[:20])} articles, newest first):

{news_text}

Generate a JSON analysis with EXACTLY this structure:
{{
  "summary": "2-4 sentences synthesizing the current market situation based on these news themes. Be specific about which events matter and why. Mention price implications concretely.",
  "key_topics": ["topic1", "topic2", "topic3", "topic4", "topic5"],
  "forward_events": [
    {{
      "event": "Short descriptive event name",
      "expected_date": "YYYY-MM-DD or natural language like 'early April 2026'",
      "bullish_scenario": "If [specific condition], {symbol} could [concrete outcome with direction]",
      "bearish_scenario": "If [specific condition], {symbol} could [concrete outcome with direction]",
      "current_lean": "bullish",
      "lean_reason": "1-2 sentence explanation based on current evidence"
    }}
  ]
}}

Rules:
- summary: synthesize themes, do NOT just list articles — give a coherent narrative
- key_topics: 5-8 important themes extracted from the news (e.g. "ETF approval", "Fed rate cut")
- forward_events: exactly 3-5 events most likely to move the price in the next 1-4 weeks
- current_lean must be one of: "bullish", "bearish", "neutral"
- Each scenario must be specific and actionable, not vague
- Return ONLY valid JSON, no markdown fences, no extra text"""

    try:
        raw = ai_chat(prompt, max_tokens=2048).strip()
        # Strip markdown code fences if Claude adds them
        if raw.startswith("```"):
            raw = raw[raw.index("\n") + 1 :]
            if "```" in raw:
                raw = raw[: raw.rindex("```")]
        data = json.loads(raw)
    except Exception as e:
        logger.error("Layer3 Claude call failed for %s: %s", symbol, e)
        return {
            "summary": "Analysis temporarily unavailable.",
            "forward_events": [],
            "key_topics": [],
            "impact_news": [],
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "cached": False,
        }

    # Build impact_news: top 5 articles by sentiment magnitude (bearish/bullish first, then neutral)
    sentiment_order = {"positive": 0, "negative": 1, "neutral": 2}
    sorted_articles = sorted(
        articles[:20],
        key=lambda a: (sentiment_order.get(a.get("sentiment", "neutral"), 2)),
    )
    impact_news = [
        {
            "news_id": a["news_id"],
            "title": a["title"] or "",
            "article_url": a["article_url"] or "",
            "published_utc": a["published_utc"] or "",
            "sentiment": a.get("sentiment") or "neutral",
            "key_discussion": a.get("key_discussion") or "",
            "ret_t1": a.get("ret_t1"),
            "ret_t5": a.get("ret_t5"),
        }
        for a in sorted_articles[:5]
    ]

    result = {
        "summary": data.get("summary", ""),
        "forward_events": data.get("forward_events", []),
        "key_topics": data.get("key_topics", []),
        "impact_news": impact_news,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cached": False,
    }

    _save_cache(symbol, result)
    return result
