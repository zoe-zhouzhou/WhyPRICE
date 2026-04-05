# WhyPRICE — Understand the "Why" Behind Every Price Move

**🔗 GitHub: [github.com/zoe-zhouzhou/WhyPRICE](https://github.com/zoe-zhouzhou/WhyPRICE)**

Since I wanted to understand the stories behind candlestick charts, I built this app.

As a stock market beginner, the news was too fragmented and I was wasting a lot of time, never understanding why prices went up or down. I built WhyPRICE to develop **event-driven thinking** — to understand the "why" behind every price move.

[![Watch Demo](docs/demo.gif)](https://github.com/zoe-zhouzhou/WhyPRICE)

## What It Does

- **News on the chart** — Dots on the candlestick chart represent news for each date. Click any dot to see the news impacting that asset at the time.
- **Filter by impact type** — Market, earnings, product, policy, competition, or management. Click a category to see related bullish or bearish news.
- **Find similar events** — Discover historical days with similar news patterns and see what happened to the price afterward.
- **AI explains price moves** — Select a date range and ask AI why the stock dropped or rallied. It tells you what events caused it.
- **AI forward analysis** — Based on recent news, AI synthesizes a market summary, identifies upcoming catalysts with bullish/bearish scenarios, and highlights key topics driving the narrative.
- **Crypto support** — Tracks BTC with news from CoinDesk, CoinTelegraph, Decrypt, The Block, and Google News.

![screenshot](docs/screenshot.png)

## How the AI Pipeline Works

```
Data Sources --> Layer 0 (rule filter) --> Layer 1 (AI batch) --> Layer 2 (on-demand) --> Layer 3 (forward)
Polygon API      reject spam/listicles    sentiment + reasons    deep analysis on click   market outlook
RSS / CryptoPanic  ~17% rejected          50 articles/call       cached in DB             cached 24h
```

**Layer 1** — Classifies each article as relevant/irrelevant, assigns sentiment (+/−/0), and extracts a key discussion summary and bullish/bearish price reasons. Runs in batches of 50 articles per AI call.

**Layer 2** — On-demand deep analysis when a user clicks an article. Returns a 200-300 word breakdown of the article's specific impact on the ticker.

**Layer 3** — Synthesizes recent news into a forward-looking market view: 2-4 sentence summary, 3-5 upcoming events with lean (bullish/bearish/neutral) and scenario pairs, and key topic chips.

All AI calls use [OpenRouter](https://openrouter.ai/) with free-model fallback across multiple providers (Google, OpenAI OSS, MiniMax, Nvidia, etc.).

## Architecture

```
Frontend (React + Vite + D3.js)          Backend (FastAPI + SQLite)
+---------------------------------+      +--------------------------------+
|  CandlestickChart (D3.js)       |      |  /api/stocks/{sym}/ohlc        |
|  +- news dots on each date      |----->|  /api/news/{sym}?date=         |
|  +- crosshair + click to lock   |      |  /api/news/{sym}/categories    |
|                                  |      |                                |
|  NewsPanel (right sidebar)       |<-----|  SQLite: whyprice.db           |
|  +- sentiment sorted             |      |  +- ohlc                      |
|  +- category filter tabs         |      |  +- news_raw                  |
|  +- up/down reasons              |      |  +- layer1_results            |
|  +- T+1/T+5 returns              |      |  +- layer2_results            |
|                                  |      |  +- layer3_results            |
|  ForwardAnalysisPanel            |<-----|  /api/analysis/forward/{sym}  |
|  +- market summary               |      |  +- Layer 3 AI (cached 24h)  |
|  +- forward events + lean        |      |                                |
|  +- key topics                   |      |  /api/analysis/range          |
|                                  |      |  +- Layer 2 range analysis    |
|  RangeAnalysisPanel              |<-----|                                |
|  +- "why did it move?" AI answer |      |                                |
+---------------------------------+      +--------------------------------+
```

## Quick Start

```bash
git clone https://github.com/zoe-zhouzhou/WhyPRICE.git
cd WhyPRICE

# Unpack the pre-built database
gunzip -k pokieticker.db.gz

# Backend (Python 3.10+)
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Frontend (Node.js 18+)
cd frontend && npm install && cd ..
```

Start both services:

```bash
# Terminal 1: Backend
source venv/bin/activate
uvicorn backend.api.main:app --reload

# Terminal 2: Frontend
cd frontend && npm run dev
```

Open **http://localhost:7777/WhyPRICE/**

### API Keys (for fetching new data)

```bash
cp .env.example .env
# Fill in your keys
```

| Key | Where to get it | Cost |
|-----|-----------------|------|
| `POLYGON_API_KEY` | [polygon.io](https://polygon.io/) | Free tier |
| `OPENROUTER_API_KEY` | [openrouter.ai](https://openrouter.ai/) | Free tier available |
| `CRYPTOPANIC_AUTH_TOKEN` | [cryptopanic.com/developers/api](https://cryptopanic.com/developers/api/) | Free tier |

```bash
# Fetch new OHLC + news
python -m backend.bulk_fetch
```

## Project Structure

```
backend/
  config.py                   # pydantic-settings, loads .env
  database.py                 # SQLite schema
  bulk_fetch.py               # Bulk download OHLC + news
  polygon/
    client.py                 # Polygon API client
  crypto/
    news.py                   # BTC news: RSS feeds + CryptoPanic API
  pipeline/
    ai_client.py              # OpenRouter client with free-model fallback
    layer0.py                 # Rule-based filter
    layer1.py                 # Batch sentiment analysis
    layer2.py                 # On-demand deep analysis + range analysis
    layer3.py                 # Forward market outlook (cached 24h)
    alignment.py              # News -> trading day + forward returns
  api/
    routers/
      stocks.py               # OHLC + stock search
      news.py                 # News feed + categories
      analysis.py             # Deep analysis, range, forward

frontend/
  src/
    App.tsx                   # Main layout
    components/
      CandlestickChart.tsx    # D3.js chart with news dots
      NewsPanel.tsx           # Sentiment-sorted news cards
      NewsCategoryPanel.tsx   # Category filter tabs
      ForwardAnalysisPanel.tsx# AI forward analysis
      RangeAnalysisPanel.tsx  # Range "why did it move" analysis
      StockSelector.tsx       # Ticker search with crypto support
```

## Tech Stack

- **Frontend**: React, TypeScript, Vite, D3.js
- **Backend**: FastAPI, SQLite (WAL mode), Pydantic
- **AI**: OpenRouter (free tier) — Gemma 3, GPT-OSS, Llama 3.3, and more
- **Data**: Polygon.io REST API, RSS feeds, CryptoPanic API

## License

MIT
