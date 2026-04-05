"""Crypto news fetcher.

Sources:
- RSS: CoinDesk, CoinTelegraph, The Block, Decrypt, Google News
- CryptoPanic API (requires free auth_token from cryptopanic.com)
"""

import hashlib
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import feedparser

from backend.config import settings

RSS_SOURCES = [
    {
        "name": "CoinDesk",
        "url": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    },
    {
        "name": "CoinTelegraph",
        "url": "https://cointelegraph.com/rss",
    },
    {
        "name": "The Block",
        "url": "https://www.theblock.co/rss.xml",
    },
    {
        "name": "Decrypt",
        "url": "https://decrypt.co/feed",
    },
    {
        "name": "Google News",
        "url": "https://news.google.com/rss/search?q=bitcoin+crypto&hl=en-US&gl=US&ceid=US:en",
    },
]

# BTC relevance keywords — used to filter RSS articles to BTC-relevant ones
BTC_KEYWORDS = [
    "bitcoin", "btc", "satoshi", "crypto", "blockchain",
    "halving", "lightning network", "coinbase", "binance",
    "grayscale", "blackrock", "spot etf", "bitcoin etf",
    "on-chain", "hash rate", "miners", "mining",
    "michael saylor", "microstrategy", "usdt", "tether",
    "bitcoin reserve", "strategic reserve",
]


def _make_id(url: str) -> str:
    """Generate a stable news ID from article URL."""
    return hashlib.sha1(url.encode()).hexdigest()[:20]


def _parse_date(entry: Dict[str, Any]) -> Optional[str]:
    """Extract published_utc from a feedparser entry."""
    # Try standard feedparser parsed time
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        try:
            dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
            return dt.isoformat()
        except Exception:
            pass

    # Try raw published string
    published = getattr(entry, "published", None)
    if published:
        try:
            dt = parsedate_to_datetime(published).astimezone(timezone.utc)
            return dt.isoformat()
        except Exception:
            pass

    return datetime.now(timezone.utc).isoformat()


def _is_btc_relevant(title: str, summary: str) -> bool:
    """Quick relevance check: does article mention BTC/crypto?"""
    text = (title + " " + summary).lower()
    return any(kw in text for kw in BTC_KEYWORDS)


def fetch_btc_news(
    start: Optional[str] = None,
    end: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch BTC-relevant news from RSS sources.

    Args:
        start: ISO date string (inclusive). If None, no lower bound.
        end: ISO date string (inclusive). If None, no upper bound.

    Returns:
        List of article dicts compatible with news_raw schema.
    """
    start_dt = datetime.fromisoformat(start).replace(tzinfo=timezone.utc) if start else None
    end_dt = (
        datetime.fromisoformat(end)
        .replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
        if end
        else None
    )

    articles: List[Dict[str, Any]] = []
    seen_ids: set = set()

    headers = {"User-Agent": "Mozilla/5.0 (compatible; PokieTicker/1.0)"}

    for source in RSS_SOURCES:
        try:
            import requests as _requests
            raw = _requests.get(source["url"], headers=headers, timeout=15)
            raw.raise_for_status()
            feed = feedparser.parse(raw.text)
            for entry in feed.entries:
                title = getattr(entry, "title", "") or ""
                summary = getattr(entry, "summary", "") or ""
                url = getattr(entry, "link", "") or ""

                if not url or not title:
                    continue

                # Filter to BTC-relevant articles
                if not _is_btc_relevant(title, summary):
                    continue

                news_id = _make_id(url)
                if news_id in seen_ids:
                    continue

                published_utc = _parse_date(entry)

                # Date range filter
                if published_utc and (start_dt or end_dt):
                    try:
                        pub_dt = datetime.fromisoformat(
                            published_utc.replace("Z", "+00:00")
                        ).astimezone(timezone.utc)
                        if start_dt and pub_dt < start_dt:
                            continue
                        if end_dt and pub_dt > end_dt:
                            continue
                    except Exception:
                        pass

                seen_ids.add(news_id)
                articles.append(
                    {
                        "id": news_id,
                        "title": title,
                        "description": summary,
                        "publisher": source["name"],
                        "author": getattr(entry, "author", None),
                        "published_utc": published_utc,
                        "article_url": url,
                        "amp_url": None,
                        "tickers": ["BTC"],
                        "insights": None,
                    }
                )
        except Exception as e:
            print(f"  RSS error [{source['name']}]: {e}")
        time.sleep(0.3)

    # Also pull from CryptoPanic if configured
    cp_articles = fetch_cryptopanic_news(start=start, end=end)
    for a in cp_articles:
        if a["id"] not in seen_ids:
            seen_ids.add(a["id"])
            articles.append(a)

    # Sort by published_utc ascending
    articles.sort(key=lambda a: a.get("published_utc") or "")
    return articles


def fetch_cryptopanic_news(
    auth_token: Optional[str] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    max_pages: int = 5,
) -> List[Dict[str, Any]]:
    """Fetch BTC news from CryptoPanic free API.

    Requires a free auth_token from https://cryptopanic.com/developers/api/
    Falls back to empty list if token is not configured.

    Args:
        auth_token: CryptoPanic API token. Reads from settings if not provided.
        start: ISO date string lower bound.
        end: ISO date string upper bound.
        max_pages: Max pages to fetch (10 posts/page on free tier).
    """
    token = auth_token or settings.cryptopanic_auth_token
    if not token:
        return []

    import requests as _requests

    start_dt = datetime.fromisoformat(start).replace(tzinfo=timezone.utc) if start else None
    end_dt = (
        datetime.fromisoformat(end)
        .replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
        if end
        else None
    )

    articles: List[Dict[str, Any]] = []
    seen_ids: set = set()

    base_url = "https://cryptopanic.com/api/free/v1/posts/"
    params = {
        "auth_token": token,
        "currencies": "BTC",
        "kind": "news",
        "public": "true",
    }

    next_url: Optional[str] = f"{base_url}?{urlencode(params)}"

    for _ in range(max_pages):
        if not next_url:
            break
        try:
            resp = _requests.get(next_url, timeout=15)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"  CryptoPanic error: {e}")
            break

        for post in data.get("results", []):
            url = post.get("url") or post.get("source", {}).get("url") or ""
            title = post.get("title") or ""
            if not url or not title:
                continue

            news_id = _make_id(url)
            if news_id in seen_ids:
                continue

            # Parse published_at
            raw_date = post.get("published_at") or post.get("created_at") or ""
            try:
                pub_dt = datetime.fromisoformat(
                    raw_date.replace("Z", "+00:00")
                ).astimezone(timezone.utc)
                published_utc = pub_dt.isoformat()
            except Exception:
                published_utc = datetime.now(timezone.utc).isoformat()
                pub_dt = datetime.fromisoformat(published_utc)

            # Date range filter
            if start_dt and pub_dt < start_dt:
                continue
            if end_dt and pub_dt > end_dt:
                continue

            seen_ids.add(news_id)
            source_name = post.get("source", {}).get("title") or "CryptoPanic"
            articles.append(
                {
                    "id": news_id,
                    "title": title,
                    "description": "",
                    "publisher": source_name,
                    "author": None,
                    "published_utc": published_utc,
                    "article_url": post.get("source", {}).get("domain")
                        and f"https://{post['source']['domain']}"
                        or url,
                    "amp_url": None,
                    "tickers": ["BTC"],
                    "insights": None,
                }
            )

        next_url = data.get("next")
        time.sleep(0.5)

    articles.sort(key=lambda a: a.get("published_utc") or "")
    return articles
