import { useState, useEffect, useRef } from 'react';
import axios from 'axios';

interface ActiveTicker {
  symbol: string;
  asset_type?: string;
}

interface SearchTicker {
  symbol: string;
  name: string;
  sector?: string;
  asset_type?: string;
}

interface Props {
  activeTickers: ActiveTicker[];
  selectedSymbol: string;
  onSelect: (symbol: string) => void;
  onAdd: (ticker: ActiveTicker) => void;
}

const GROUPS: Record<string, string[]> = {
  'Crypto': ['BTC', 'ETH', 'SOL', 'XRP', 'BNB', 'ADA', 'DOGE', 'AVAX'],
  'Tech': ['AAPL', 'MSFT', 'GOOGL', 'GOOG', 'META', 'AMZN', 'CRM', 'ORCL', 'IBM', 'CSCO', 'NOW', 'WDAY', 'SNOW', 'DELL', 'ADBE'],
  'AI / Chip': ['NVDA', 'AMD', 'TSM', 'AVGO', 'INTC', 'QCOM', 'ARM', 'AMAT', 'LRCX', 'MU', 'MRVL', 'SMCI', 'CRWV', 'TXN', 'ASML'],
  'AI Software': ['AI', 'SOUN', 'SOUNW', 'CRWD', 'ANET', 'IDCC'],
  'EV / Auto': ['TSLA', 'RIVN', 'LCID', 'NIO', 'LI', 'BYDDY', 'F', 'GM', 'STLA', 'TM'],
  'China': ['BABA', 'JD', 'BIDU', 'NIO', 'LI', 'BILI', 'NTES', 'SE', 'MCHI', 'FXI'],
  'Finance': ['V', 'MA', 'GS', 'MS', 'BAC', 'WFC', 'C', 'BLK', 'COIN', 'HOOD', 'MARA'],
  'Media': ['NFLX', 'DIS', 'ROKU', 'WBD', 'ZM'],
  'Consumer': ['COST', 'WMT', 'HD', 'TGT', 'NKE', 'SBUX', 'MCD', 'CMG', 'KO', 'EBAY', 'MELI'],
  'Health': ['UNH', 'JNJ', 'LLY', 'MRNA', 'NVO'],
  'Energy': ['XOM', 'CVX', 'OXY', 'XLE', 'USO'],
  'Telecom': ['T', 'VZ'],
  'Other': ['BA', 'UBER', 'GME', 'AMC', 'MULN', 'SQ', 'FB', 'AMJB', 'GLD', 'XLU', 'XLY', 'DIDI'],
};

function AssetBadge({ assetType }: { assetType?: string }) {
  if (assetType === 'crypto') return <span className="ticker-type-badge badge-crypto">CRYPTO</span>;
  if (assetType === 'commodity') return <span className="ticker-type-badge badge-commodity">CMDTY</span>;
  return null;
}

export default function StockSelector({ activeTickers, selectedSymbol, onSelect, onAdd }: Props) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchTicker[]>([]);
  const [showSearch, setShowSearch] = useState(false);
  const [showPanel, setShowPanel] = useState(false);
  const searchRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setShowSearch(false);
      }
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        setShowPanel(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  function handleSearch(q: string) {
    setQuery(q);
    if (timerRef.current) clearTimeout(timerRef.current);
    if (q.length < 1) {
      setResults([]);
      setShowSearch(false);
      return;
    }
    timerRef.current = setTimeout(async () => {
      try {
        const res = await axios.get(`/api/stocks/search?q=${encodeURIComponent(q)}`);
        setResults(res.data);
        setShowSearch(true);
      } catch {
        setResults([]);
      }
    }, 300);
  }

  function handlePick(ticker: SearchTicker) {
    setQuery('');
    setShowSearch(false);
    setShowPanel(false);
    if (!activeTickers.some((t) => t.symbol === ticker.symbol)) {
      onAdd({ symbol: ticker.symbol, asset_type: ticker.asset_type });
    }
    onSelect(ticker.symbol);
  }

  function handleSelectTicker(sym: string) {
    setShowPanel(false);
    onSelect(sym);
  }

  // Build lookup maps
  const activeSymbolSet = new Set(activeTickers.map((t) => t.symbol));
  const assetTypeMap = new Map(activeTickers.map((t) => [t.symbol, t.asset_type]));

  // Build groups filtered to only tickers that exist in our data
  const renderedGroups = Object.entries(GROUPS)
    .map(([label, symbols]) => ({
      label,
      symbols: symbols.filter((s) => activeSymbolSet.has(s)),
    }))
    .filter((g) => g.symbols.length > 0);

  const assigned = new Set(renderedGroups.flatMap((g) => g.symbols));
  const ungrouped = activeTickers
    .filter((t) => !assigned.has(t.symbol))
    .map((t) => t.symbol)
    .sort();
  if (ungrouped.length > 0) {
    const otherGroup = renderedGroups.find((g) => g.label === 'Other');
    if (otherGroup) {
      otherGroup.symbols.push(...ungrouped);
    } else {
      renderedGroups.push({ label: 'Other', symbols: ungrouped });
    }
  }

  const selectedAssetType = assetTypeMap.get(selectedSymbol);

  return (
    <div className="stock-selector">
      {/* Current ticker button — click to open dropdown */}
      <div className="ticker-dropdown-wrapper" ref={panelRef}>
        <button
          className="ticker-current"
          onClick={() => setShowPanel((v) => !v)}
        >
          <span className="ticker-current-symbol">{selectedSymbol || '---'}</span>
          {selectedAssetType && <AssetBadge assetType={selectedAssetType} />}
          <span className={`ticker-arrow ${showPanel ? 'open' : ''}`}>&#9662;</span>
        </button>

        {showPanel && (
          <div className="ticker-panel">
            {renderedGroups.map((group) => (
              <div className="ticker-panel-group" key={group.label}>
                <div className="ticker-panel-group-label">{group.label}</div>
                <div className="ticker-panel-group-items">
                  {group.symbols.map((sym) => (
                    <button
                      key={sym}
                      className={`ticker-panel-item ${sym === selectedSymbol ? 'active' : ''}`}
                      onClick={() => handleSelectTicker(sym)}
                    >
                      {sym}
                      {assetTypeMap.get(sym) === 'crypto' && (
                        <span className="ticker-item-dot-crypto" />
                      )}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Search */}
      <div className="search-wrapper" ref={searchRef}>
        <input
          type="text"
          placeholder="Search assets..."
          value={query}
          onChange={(e) => handleSearch(e.target.value)}
          onFocus={() => results.length > 0 && setShowSearch(true)}
        />
        {showSearch && results.length > 0 && (
          <ul className="search-dropdown">
            {results.map((t) => (
              <li key={t.symbol} onClick={() => handlePick(t)}>
                <strong>{t.symbol}</strong>
                {t.asset_type === 'crypto' && <AssetBadge assetType={t.asset_type} />}
                <span>{t.name}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
