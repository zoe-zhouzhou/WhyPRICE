# WhyPRICE — Understand the "Why" Behind Every BTC Price Move

> Forked from [owengetinfo-design/PokieTicker](https://github.com/owengetinfo-design/PokieTicker) with significant modifications: BTC-only focus, AI pipeline (Layer 1–3), OpenRouter integration, and forward analysis panel.

I built this because I wanted to stop staring at candlestick charts without knowing what actually happened. WhyPRICE connects every price move to the news that caused it — and uses AI to explain it in plain language.

[![Watch Demo](docs/demo.gif)](https://github.com/zoe-zhouzhou/WhyPRICE)

## What It Does

**News on the chart** — Every dot on the BTC candlestick chart is a news event. Click any dot to lock on that article and see exactly what was happening in the market that day.

**Category filters** — News is automatically sorted into categories (Regulation, Institutional, Macro, On-chain, Exchange, Sentiment). Click a category to highlight its articles on the chart and see the bullish/bearish breakdown.

**AI explains price moves** — Drag to select any date range on the chart, then ask AI "why did BTC drop 15% here?" It reads the news from that period and tells you what events drove the move.

**AI forward analysis** — Based on recent news, AI synthesizes:
- A 3-5 sentence market summary of what's happening now
- 3-5 upcoming events to watch, each with a bullish scenario, bearish scenario, and AI's current lean
- Key topic chips (ETF flows, regulation, macro, etc.)
- The 5 highest-impact recent news articles

**Similar historical days** — Find past BTC days with similar news patterns and see how price moved afterward.

![screenshot](docs/screenshot.png)

## How the AI Pipeline Works

```
Data Sources          Layer 0           Layer 1           Layer 2          Layer 3
--------------        --------          -------           -------          -------
CoinGecko OHLC        Rule filter       Batch sentiment   On-demand deep   Forward outlook
RSS feeds       -->   Reject spam  -->  50 articles/call  analysis         Cached 24h
CryptoPanic           ~17% rejected     Relevance + tone  on user click
Google News RSS                         Key discussion
```

**Layer 0** — Fast rule-based filter: rejects price-only summaries, unrelated content, and spam. Runs on ingest.

**Layer 1** — For each article: is it relevant to BTC? What's the sentiment (+/−/neutral)? What's the key discussion point? What could push price up, and what could push it down? Processed in batches of 50 per AI call.

**Layer 2** — On-demand when a user clicks an article or selects a date range. Returns a 200-300 word breakdown of market impact.

**Layer 3** — Runs daily. Reads the last 7 days of high-impact news and generates a forward-looking market view: summary + upcoming events with bullish/bearish scenarios.

All AI calls go through [OpenRouter](https://openrouter.ai/) using free models with automatic fallback across providers (Google AI Studio, OpenAI OSS, MiniMax, Nvidia, Arcee, Llama).

## Architecture

```
Frontend (React + Vite + D3.js)              Backend (FastAPI + SQLite)
+--------------------------------------+    +------------------------------------+
|  CandlestickChart (D3.js)            |    |  /api/stocks/BTC/ohlc              |
|  +- news dots per date               |--->|  /api/news/BTC?date=               |
|  +- drag to select range             |    |  /api/news/BTC/categories          |
|  +- click dot to lock article        |    |  /api/news/BTC/particles           |
|                                      |    |                                    |
|  NewsPanel (right sidebar)           |<---|  SQLite: whyprice.db               |
|  +- sentiment sorted                 |    |  +- ohlc                          |
|  +- category filter tabs             |    |  +- news_raw                      |
|  +- bullish/bearish reasons          |    |  +- layer0/1/2/3_results          |
|  +- T+1/T+5 price returns            |    |  +- news_aligned                  |
|                                      |    |                                    |
|  ForwardAnalysisPanel                |<---|  /api/analysis/forward/BTC        |
|  +- AI market summary                |    |  (Layer 3, cached 24h)            |
|  +- upcoming event cards             |    |                                    |
|  +- bullish / bearish scenarios      |    |  /api/analysis/range              |
|  +- key topic chips                  |    |  /api/analysis/deep               |
|                                      |    |                                    |
|  RangeAnalysisPanel                  |<---|  (Layer 2, on-demand)             |
|  +- "why did it move?" AI answer     |    |                                    |
+--------------------------------------+    +------------------------------------+
```

## Quick Start

```bash
git clone https://github.com/zoe-zhouzhou/WhyPRICE.git
cd WhyPRICE

# Backend (Python 3.10+)
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Frontend (Node.js 18+)
cd frontend && npm install && cd ..
```

Start both services:

```bash
# Terminal 1 — Backend
source venv/bin/activate
uvicorn backend.api.main:app --reload

# Terminal 2 — Frontend
cd frontend && npm run dev
```

Open **http://localhost:7777/WhyPRICE/**

### API Keys

```bash
cp .env.example .env
# Edit .env with your keys
```

| Key | Where to get it | Used for |
|-----|-----------------|----------|
| `OPENROUTER_API_KEY` | [openrouter.ai](https://openrouter.ai/) | All AI analysis (free tier available) |
| `POLYGON_API_KEY` | [polygon.io](https://polygon.io/) | BTC news fetch |
| `CRYPTOPANIC_AUTH_TOKEN` | [cryptopanic.com/developers/api](https://cryptopanic.com/developers/api/) | Additional BTC news |
| `COINGECKO_API_KEY` | [coingecko.com/api](https://www.coingecko.com/api/documentation) | BTC OHLC data (optional) |

To fetch fresh data:

```bash
python -m backend.bulk_fetch
```

## Project Structure

```
backend/
  config.py                   # pydantic-settings, loads .env
  database.py                 # SQLite schema and migrations
  bulk_fetch.py               # Fetch OHLC + news on demand
  crypto/
    news.py                   # BTC news: RSS (CoinDesk, CoinTelegraph, Google News) + CryptoPanic
  pipeline/
    ai_client.py              # OpenRouter client with free-model fallback
    layer0.py                 # Rule-based article filter
    layer1.py                 # Batch sentiment + relevance (50 articles/call)
    layer2.py                 # On-demand deep analysis + range analysis
    layer3.py                 # Forward market outlook (cached 24h)
    alignment.py              # Map news to BTC calendar days + forward returns
    similarity.py             # Similar article search (TF-IDF cosine)
  ml/
    similar.py                # Similar historical days (feature cosine, no ML model)
  api/
    routers/
      stocks.py               # OHLC data
      news.py                 # News feed, categories, particles, timeline
      analysis.py             # Deep analysis, range Q&A, forward outlook

frontend/src/
  App.tsx                     # Main layout + state
  components/
    CandlestickChart.tsx      # D3.js chart with news dots + range select
    NewsPanel.tsx             # Sentiment-sorted news cards
    NewsCategoryPanel.tsx     # Category filter tabs
    ForwardAnalysisPanel.tsx  # AI forward analysis panel
    RangeAnalysisPanel.tsx    # Range "why did it move" panel
    StockSelector.tsx         # Ticker selector with crypto badge
```

## Tech Stack

- **Frontend**: React, TypeScript, Vite, D3.js, Axios
- **Backend**: FastAPI, SQLite (WAL mode), Pydantic Settings
- **AI**: OpenRouter free tier — Gemma 3, GPT-OSS 120B, Llama 3.3, MiniMax, Nvidia Nemotron
- **Data**: CoinGecko (OHLC), Polygon.io (news), CryptoPanic, RSS feeds (CoinDesk, CoinTelegraph, The Block, Decrypt, Google News)

## What Changed from the Original Fork

The original [PokieTicker](https://github.com/owengetinfo-design/PokieTicker) was built for US stocks with an XGBoost prediction model. This fork:

- **Removed** XGBoost / scikit-learn ML model and all prediction infrastructure
- **Added** AI pipeline (Layer 1–3) using OpenRouter free models
- **Switched** from stock-focused to BTC-only, with 24/7 calendar day alignment
- **Added** Layer 3 forward analysis panel (market summary + upcoming events)
- **Added** BTC news sources: RSS aggregation, CryptoPanic, Google News date-range queries
- **Switched** OHLC source from Polygon to CoinGecko (free, no geo-restriction)
- **Rebranded** UI from PokieTicker to WhyPRICE

## License

MIT
