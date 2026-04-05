import { useState, useEffect } from 'react';
import axios from 'axios';

interface CategoryInfo {
  label: string;
  count: number;
  article_ids: string[];
  positive_ids: string[];
  negative_ids: string[];
  neutral_ids: string[];
}

interface CategoriesResponse {
  categories: Record<string, CategoryInfo>;
  total: number;
}

interface Props {
  symbol: string;
  date: string | null;
  activeCategory: string | null;
  onCategoryChange: (category: string | null, articleIds: string[], color?: string) => void;
}

const CATEGORY_META: Record<string, { icon: string; zh: string; color: string }> = {
  // Crypto (BTC) categories
  regulation:    { icon: '🏛️', zh: 'Regulation',     color: '#f59e0b' },
  institutional: { icon: '🏦', zh: 'Institutional',   color: '#667eea' },
  macro:         { icon: '🌍', zh: 'Macro',            color: '#8b5cf6' },
  onchain:       { icon: '⛓️', zh: 'On-Chain',         color: '#10b981' },
  exchange:      { icon: '🔄', zh: 'Exchange',         color: '#06b6d4' },
  sentiment:     { icon: '📊', zh: 'Sentiment',        color: '#ef4444' },
  // Stock categories (kept for backward compatibility)
  market:        { icon: '📈', zh: 'Market Impact',   color: '#667eea' },
  policy:        { icon: '🏛️', zh: 'Policy Impact',   color: '#f59e0b' },
  earnings:      { icon: '💰', zh: 'Earnings',         color: '#10b981' },
  product_tech:  { icon: '🚀', zh: 'Product & Tech',  color: '#8b5cf6' },
  competition:   { icon: '⚔️',  zh: 'Competition',    color: '#ef4444' },
  management:    { icon: '👤', zh: 'Management',       color: '#06b6d4' },
};

export default function NewsCategoryPanel({ symbol, date, activeCategory, onCategoryChange }: Props) {
  const [categories, setCategories] = useState<Record<string, CategoryInfo>>({});

  useEffect(() => {
    setCategories({});          // clear stale data immediately on date/symbol change
    if (!symbol || !date) return;
    axios
      .get<CategoriesResponse>(`/api/news/${symbol}/categories?date=${date}`)
      .then((res) => setCategories(res.data.categories))
      .catch(() => {});
  }, [symbol, date]);

  const keys = Object.keys(categories);
  if (keys.length === 0) return null;

  return (
    <div className="news-category-wrap">
      <div className="news-category-bar">
        {keys.map((key) => {
          const cat = categories[key];
          const meta = CATEGORY_META[key] || { icon: '📌', zh: key, color: '#667eea' };
          const isActive = activeCategory === key;
          return (
            <button
              key={key}
              className={`category-tag ${isActive ? 'category-tag-active' : ''}`}
              style={{
                '--tag-color': meta.color,
                '--tag-color-bg': `${meta.color}18`,
                '--tag-color-bg-active': `${meta.color}30`,
              } as React.CSSProperties}
              onClick={() => {
                if (isActive) {
                  onCategoryChange(null, []);
                } else {
                  onCategoryChange(key, cat.article_ids, meta.color);
                }
              }}
            >
              <span className="category-tag-icon">{meta.icon}</span>
              <div className="category-tag-body">
                <span className="category-tag-label">{meta.zh}</span>
                <span className="category-tag-count">{cat.count} articles</span>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
