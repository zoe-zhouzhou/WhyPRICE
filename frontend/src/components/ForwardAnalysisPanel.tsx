import { useState, useEffect } from 'react';
import axios from 'axios';

interface ForwardEvent {
  event: string;
  expected_date: string;
  bullish_scenario: string;
  bearish_scenario: string;
  current_lean: 'bullish' | 'bearish' | 'neutral';
  lean_reason: string;
}

interface ImpactNewsItem {
  news_id: string;
  title: string;
  article_url: string;
  published_utc: string;
  sentiment: string;
  key_discussion: string;
  ret_t1: number | null;
  ret_t5: number | null;
}

interface ForwardAnalysis {
  summary: string;
  forward_events: ForwardEvent[];
  key_topics: string[];
  impact_news: ImpactNewsItem[];
  generated_at: string;
  cached: boolean;
}

interface Props {
  symbol: string;
}

function pct(v: number | null) {
  if (v === null || v === undefined) return null;
  const val = v * 100;
  const color = val > 0 ? '#26a69a' : val < 0 ? '#ef5350' : '#888';
  return (
    <span style={{ color, fontWeight: 600 }}>
      {val > 0 ? '+' : ''}
      {val.toFixed(2)}%
    </span>
  );
}

function LeanBadge({ lean }: { lean: string }) {
  if (lean === 'bullish')
    return <span className="lean-badge lean-bullish">▲ Bullish</span>;
  if (lean === 'bearish')
    return <span className="lean-badge lean-bearish">▼ Bearish</span>;
  return <span className="lean-badge lean-neutral">─ Neutral</span>;
}

export default function ForwardAnalysisPanel({ symbol }: Props) {
  const [analysis, setAnalysis] = useState<ForwardAnalysis | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function fetchAnalysis(force = false) {
    if (!symbol) return;
    setLoading(true);
    setError(null);
    axios
      .get<ForwardAnalysis>(`/api/analysis/forward/${symbol}${force ? '?force=true' : ''}`)
      .then((res) => setAnalysis(res.data))
      .catch(() => setError('Failed to load analysis'))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    setAnalysis(null);
    fetchAnalysis();
  }, [symbol]);

  const generatedLabel = analysis
    ? new Date(analysis.generated_at).toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : null;

  return (
    <div className="forward-panel">
      {/* Header */}
      <div className="forward-panel-header">
        <h2>AI Analysis</h2>
        <div className="forward-panel-meta">
          {analysis && (
            <>
              {analysis.cached && <span className="cache-badge">cached</span>}
              <span className="generated-at">{generatedLabel}</span>
            </>
          )}
          <button
            className="refresh-btn"
            onClick={() => fetchAnalysis(true)}
            disabled={loading}
            title="Regenerate analysis"
          >
            {loading ? '...' : '↺'}
          </button>
        </div>
      </div>

      {loading && !analysis && (
        <div className="forward-loading">
          <div className="forward-loading-spinner" />
          <span>Generating AI analysis…</span>
        </div>
      )}

      {error && <div className="forward-error">{error}</div>}

      {analysis && (
        <>
          {/* Market Summary */}
          <section className="forward-section">
            <div className="forward-section-title">Market Summary</div>
            <p className="forward-summary">{analysis.summary}</p>
          </section>

          {/* Forward Events */}
          {analysis.forward_events.length > 0 && (
            <section className="forward-section">
              <div className="forward-section-title">Forward Events</div>
              <div className="events-list">
                {analysis.forward_events.map((ev, i) => (
                  <div key={i} className="event-card">
                    <div className="event-card-top">
                      <span className="event-name">{ev.event}</span>
                      <span className="event-date">{ev.expected_date}</span>
                    </div>
                    <div className="event-lean">
                      <LeanBadge lean={ev.current_lean} />
                      <span className="event-lean-reason">{ev.lean_reason}</span>
                    </div>
                    <div className="event-scenarios">
                      <div className="scenario scenario-bull">
                        <span className="scenario-icon">▲</span>
                        {ev.bullish_scenario}
                      </div>
                      <div className="scenario scenario-bear">
                        <span className="scenario-icon">▼</span>
                        {ev.bearish_scenario}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Key Topics */}
          {analysis.key_topics.length > 0 && (
            <section className="forward-section">
              <div className="forward-section-title">Key Topics</div>
              <div className="topics-list">
                {analysis.key_topics.map((topic, i) => (
                  <span key={i} className="topic-chip">
                    {topic}
                  </span>
                ))}
              </div>
            </section>
          )}

          {/* Key Impact News */}
          {analysis.impact_news.length > 0 && (
            <section className="forward-section">
              <div className="forward-section-title">Key Impact News</div>
              <div className="impact-news-list">
                {analysis.impact_news.map((item) => (
                  <div key={item.news_id} className="impact-news-item">
                    <div className="impact-news-top">
                      <span
                        className={`sentiment-dot ${item.sentiment || 'neutral'}`}
                      />
                      <a
                        href={item.article_url}
                        target="_blank"
                        rel="noreferrer"
                        className="impact-news-title"
                      >
                        {item.title}
                      </a>
                    </div>
                    {item.key_discussion && (
                      <p className="impact-news-discussion">{item.key_discussion}</p>
                    )}
                    <div className="impact-news-footer">
                      <span className="impact-news-date">
                        {(item.published_utc || '').slice(0, 10)}
                      </span>
                      {item.ret_t1 !== null && (
                        <span className="ret-chip">T+1 {pct(item.ret_t1)}</span>
                      )}
                      {item.ret_t5 !== null && (
                        <span className="ret-chip">T+5 {pct(item.ret_t5)}</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
