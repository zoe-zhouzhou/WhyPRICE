import { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';
import StockSelector from './components/StockSelector';
import CandlestickChart from './components/CandlestickChart';
import NewsPanel from './components/NewsPanel';

type SentimentFilter = 'all' | 'positive' | 'negative';
import NewsCategoryPanel from './components/NewsCategoryPanel';
import RangeAnalysisPanel from './components/RangeAnalysisPanel';
import RangeQueryPopup from './components/RangeQueryPopup';
import RangeNewsPanel from './components/RangeNewsPanel';
import SimilarDaysPanel from './components/SimilarDaysPanel';
import ForwardAnalysisPanel from './components/ForwardAnalysisPanel';
import './App.css';

interface RangeSelection {
  startDate: string;
  endDate: string;
  priceChange?: number;
  popupX?: number;
  popupY?: number;
}

interface ArticleSelection {
  newsId: string;
  date: string;
}

interface ActiveTicker {
  symbol: string;
  asset_type?: string;
}

function App() {
  const [activeTickers, setActiveTickers] = useState<ActiveTicker[]>([]);
  const [selectedSymbol, setSelectedSymbol] = useState('');

  const [selectedDate, setSelectedDate] = useState<string | null>(null); // NewsPanel
  const [hoveredOhlc, setHoveredOhlc] = useState<{
    date: string;
    open: number;
    high: number;
    low: number;
    close: number;
    change: number;
  } | null>(null);
  const [selectedRange, setSelectedRange] = useState<RangeSelection | null>(null);
  const [rangeQuestion, setRangeQuestion] = useState<string | null>(null);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [selectedArticle, setSelectedArticle] = useState<ArticleSelection | null>(null);

  // Locked article state (click-to-lock)
  const [lockedArticle, setLockedArticle] = useState<ArticleSelection | null>(null);

  // News category filter
  const [activeCategory, setActiveCategory] = useState<string | null>(null);
  const [activeCategoryIds, setActiveCategoryIds] = useState<string[] | null>(null);
  const [activeCategoryColor, setActiveCategoryColor] = useState<string | null>(null);

  // Sentiment filter (All / Bullish / Bearish)
  const [sentimentFilter, setSentimentFilter] = useState<SentimentFilter>('all');

  // Chart area ref for popup positioning
  const chartAreaRef = useRef<HTMLDivElement>(null);
  const [chartRect, setChartRect] = useState<DOMRect | undefined>(undefined);

  // Load tickers on mount
  useEffect(() => {
    axios
      .get('/api/stocks')
      .then((res) => {
        const tickers: ActiveTicker[] = res.data
          .filter((t: any) => t.last_ohlc_fetch)
          .map((t: any) => ({ symbol: t.symbol, asset_type: t.asset_type }));
        setActiveTickers(tickers);
        if (tickers.length > 0 && !selectedSymbol) {
          setSelectedSymbol(tickers[0].symbol);
        }
      })
      .catch(console.error);
  }, []);

  // Auto-select latest news date when symbol changes
  useEffect(() => {
    if (!selectedSymbol) return;
    axios
      .get(`/api/news/${selectedSymbol}/timeline`)
      .then((res) => {
        if (res.data.length > 0) {
          const latest = res.data[res.data.length - 1];
          setSelectedDate(latest.trade_date);
        }
      })
      .catch(() => {});
  }, [selectedSymbol]);

  // Update chartRect when range is selected (for popup positioning)
  useEffect(() => {
    if (selectedRange && chartAreaRef.current) {
      setChartRect(chartAreaRef.current.getBoundingClientRect());
    }
  }, [selectedRange]);

  const handleHover = useCallback(
    (
      _date: string | null,
      ohlc?: { date: string; open: number; high: number; low: number; close: number; change: number }
    ) => {
      // Hover only updates the OHLC header display, not the news panel
      setHoveredOhlc(ohlc || null);
    },
    []
  );

  const handleRangeSelect = useCallback((range: RangeSelection | null) => {
    setSelectedRange(range);
    setRangeQuestion(null);
    if (range) {
      setSelectedDay(null);
      setSelectedArticle(null);
      setLockedArticle(null);
    }
  }, []);

  const handleArticleSelect = useCallback((article: ArticleSelection | null) => {
    if (article === null) {
      setLockedArticle(null);
      setSelectedArticle(null);
      return;
    }
    // Toggle: click same dot → unlock, different dot → lock new
    setLockedArticle((prev) => {
      if (prev && prev.newsId === article.newsId) {
        setSelectedArticle(null);
        return null;
      }
      setSelectedArticle(article);
      setSelectedRange(null);
      setRangeQuestion(null);
      setSelectedDay(null);
      setSelectedDate(article.date); // click on dot → update news panel
      return article;
    });
  }, []);

  // Chart background click: show news for that date (not SimilarDaysPanel)
  const handleDayClick = useCallback((date: string) => {
    setSelectedDate(date); // click → update news panel
    setLockedArticle(null);
    setSelectedArticle(null);
    setSelectedRange(null);
    setRangeQuestion(null);
  }, []);

  // "Find Similar" button in news cards: open SimilarDaysPanel
  const handleFindSimilar = useCallback((date: string) => {
    setSelectedDay(date);
    setSelectedRange(null);
    setRangeQuestion(null);
    setSelectedArticle(null);
    setLockedArticle(null);
  }, []);

  const handleRangeAsk = useCallback((question: string) => {
    setRangeQuestion(question);
  }, []);

  const handleCategoryChange = useCallback(
    (category: string | null, articleIds: string[], color?: string) => {
      setActiveCategory(category);
      // null = no category selected; [] = selected but 0 articles; [...] = active filter
      setActiveCategoryIds(category === null ? null : articleIds);
      setActiveCategoryColor(color ?? null);
      setSentimentFilter('all');
    },
    []
  );

  function handleSelectSymbol(symbol: string) {
    setSelectedSymbol(symbol);
    setSelectedDate(null);
    setHoveredOhlc(null);
    setSelectedRange(null);
    setRangeQuestion(null);
    setSelectedDay(null);
    setSelectedArticle(null);
    setLockedArticle(null);
    setActiveCategory(null);
    setActiveCategoryIds(null);
    setActiveCategoryColor(null);
    setSentimentFilter('all');
  }

  function handleAddTicker(ticker: ActiveTicker) {
    if (!activeTickers.some((t) => t.symbol === ticker.symbol)) {
      setActiveTickers((prev) => [...prev, ticker]);
      axios.post('/api/stocks', { symbol: ticker.symbol }).catch(console.error);
    }
  }

  // Effective date for NewsPanel: locked article takes priority over click-selected date
  const effectiveDate = lockedArticle?.date ?? selectedDate;
  const isLocked = lockedArticle !== null;

  // Reset category filter whenever effective date changes
  useEffect(() => {
    setActiveCategory(null);
    setActiveCategoryIds(null);
    setActiveCategoryColor(null);
    setSentimentFilter('all');
  }, [effectiveDate]);

  // Right panel priority: rangeQuestion > rangeNews > selectedDay (Find Similar) > default NewsPanel
  function renderRightPanel() {
    if (selectedRange && rangeQuestion) {
      return (
        <RangeAnalysisPanel
          symbol={selectedSymbol}
          startDate={selectedRange.startDate}
          endDate={selectedRange.endDate}
          question={rangeQuestion}
          onClear={() => {
            setSelectedRange(null);
            setRangeQuestion(null);
          }}
        />
      );
    }
    if (selectedRange && !rangeQuestion) {
      return (
        <RangeNewsPanel
          symbol={selectedSymbol}
          startDate={selectedRange.startDate}
          endDate={selectedRange.endDate}
          priceChange={selectedRange.priceChange}
          onClose={() => setSelectedRange(null)}
          onAskAI={handleRangeAsk}
        />
      );
    }
    if (selectedDay) {
      return (
        <SimilarDaysPanel
          symbol={selectedSymbol}
          date={selectedDay}
          onClose={() => setSelectedDay(null)}
        />
      );
    }
    return (
      <NewsPanel
        symbol={selectedSymbol}
        hoveredDate={effectiveDate}
        onFindSimilar={handleFindSimilar}
        highlightedNewsId={selectedArticle?.newsId || null}
        isLocked={isLocked}
        onUnlock={() => {
          setLockedArticle(null);
          setSelectedArticle(null);
        }}
        activeCategoryIds={activeCategoryIds}
        sentimentFilter={sentimentFilter}
        onSentimentChange={setSentimentFilter}
      />
    );
  }

  return (
    <div className="app">
      <header className="app-header">
        <div className="header-left">
          <h1>WhyPRICE</h1>
        </div>
        <StockSelector
          activeTickers={activeTickers}
          selectedSymbol={selectedSymbol}
          onSelect={handleSelectSymbol}
          onAdd={handleAddTicker}
        />
        {selectedRange ? (
          <div className="header-ohlc">
            <span className="ohlc-date">{selectedRange.startDate} ~ {selectedRange.endDate}</span>
            <span className="range-badge">Range Selected</span>
          </div>
        ) : hoveredOhlc ? (
          <div className="header-ohlc">
            <span className="ohlc-date">{hoveredOhlc.date}</span>
            <span className="ohlc-label">O</span>
            <span className="ohlc-val">${hoveredOhlc.open.toFixed(2)}</span>
            <span className="ohlc-label">H</span>
            <span className="ohlc-val">${hoveredOhlc.high.toFixed(2)}</span>
            <span className="ohlc-label">L</span>
            <span className="ohlc-val">${hoveredOhlc.low.toFixed(2)}</span>
            <span className="ohlc-label">C</span>
            <span className="ohlc-val">${hoveredOhlc.close.toFixed(2)}</span>
            <span className={`ohlc-change ${hoveredOhlc.change >= 0 ? 'up' : 'down'}`}>
              {hoveredOhlc.change >= 0 ? '+' : ''}
              {hoveredOhlc.change.toFixed(2)}%
            </span>
          </div>
        ) : null}
        <div className="header-right">
          <a
            href="https://github.com/zoe-zhouzhou/WhyPRICE"
            target="_blank"
            rel="noopener noreferrer"
            className="header-link header-github"
          >
            <svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor">
              <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" />
            </svg>
            <span className="github-text">GitHub</span>
          </a>
        </div>
      </header>

      <main className="app-main">
        <div className="chart-area" ref={chartAreaRef}>
          {selectedSymbol ? (
            <>
              <CandlestickChart
                symbol={selectedSymbol}
                lockedNewsId={lockedArticle?.newsId ?? null}
                highlightedArticleIds={activeCategoryIds && activeCategoryIds.length > 0 ? activeCategoryIds : null}
                highlightColor={activeCategoryColor}
                onHover={handleHover}
                onRangeSelect={handleRangeSelect}
                onArticleSelect={handleArticleSelect}
                onDayClick={handleDayClick}
              />
              {selectedRange && !rangeQuestion && (
                <RangeQueryPopup
                  range={selectedRange}
                  chartRect={chartRect}
                  onAsk={handleRangeAsk}
                  onClose={() => setSelectedRange(null)}
                />
              )}
            </>
          ) : (
            <div className="chart-placeholder">Select a ticker to view the chart</div>
          )}
        </div>
        {selectedSymbol && (
          <div className="prediction-area">
            <ForwardAnalysisPanel symbol={selectedSymbol} />
          </div>
        )}
        <div className="news-area">
          {selectedSymbol && (
            <NewsCategoryPanel
              symbol={selectedSymbol}
              date={effectiveDate}
              activeCategory={activeCategory}
              onCategoryChange={handleCategoryChange}
            />
          )}
          {renderRightPanel()}
        </div>
      </main>
    </div>
  );
}

export default App;
