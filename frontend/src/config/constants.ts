import type { SearchMode, SortKey } from '../types/search';

/** Engine constants mirrored from `backend/indexing/barrels.py`. */
export const ENGINE = {
  N_BARRELS: 32,
  MAX_CACHED_BARRELS: 8,
  BARREL_SIZE_MB: 39,
  RAM_LIMIT_MB: 2048,
  /** Query latency SLA: < 500 ms single-word, < 1500 ms five-word. */
  SLA_SINGLE_WORD_MS: 500,
  SLA_FIVE_WORD_MS: 1500,
  /** Trie autocomplete SLA. */
  SLA_AUTOCOMPLETE_MS: 100,
  /** Dynamic indexing must finish in under a minute. */
  SLA_INDEXING_MS: 60_000,
} as const;

export const UI = {
  PAGE_SIZE: 12,
  AUTOCOMPLETE_DEBOUNCE_MS: 75,
  MIN_SUGGEST_PREFIX: 1,
} as const;

/** Interpolated latency target for a query with `n` tokens (1 → 500 ms, 5+ → 1500 ms). */
export function slaForTokens(n: number): number {
  const k = Math.min(Math.max(n, 1), 5);
  return ENGINE.SLA_SINGLE_WORD_MS + ((k - 1) * (ENGINE.SLA_FIVE_WORD_MS - ENGINE.SLA_SINGLE_WORD_MS)) / 4;
}

/** Steam's genre taxonomy (values used in the dataset's `genres` column). */
export const STEAM_GENRES = [
  'Action',
  'Adventure',
  'Casual',
  'Indie',
  'Massively Multiplayer',
  'RPG',
  'Racing',
  'Simulation',
  'Sports',
  'Strategy',
  'Early Access',
  'Free To Play',
] as const;

/** Most common Steam store categories (dataset `categories` column). */
export const STEAM_CATEGORIES = [
  'Single-player',
  'Multi-player',
  'Co-op',
  'Online Co-op',
  'PvP',
  'Online PvP',
  'Cross-Platform Multiplayer',
  'Steam Achievements',
  'Full controller support',
  'Steam Cloud',
  'Steam Workshop',
  'Steam Trading Cards',
  'Remote Play Together',
  'In-App Purchases',
  'VR Support',
] as const;

export const SORT_OPTIONS: ReadonlyArray<{ value: SortKey; label: string }> = [
  { value: 'relevance', label: 'Relevance' },
  { value: 'release_date', label: 'Release Date' },
  { value: 'positive_ratio', label: 'Positive Ratio' },
  { value: 'review_count', label: 'Review Count' },
  { value: 'peak_ccu', label: 'Peak CCU' },
];

export const MODE_OPTIONS: ReadonlyArray<{ value: SearchMode; label: string; hint: string }> = [
  { value: 'keyword', label: 'Keyword', hint: 'Exact lexicon matches from the inverted-index barrels' },
  { value: 'semantic', label: 'Semantic', hint: 'GloVe/FastText neighbours expand the query' },
  { value: 'hybrid', label: 'Hybrid', hint: 'Exact matches first, boosted by semantic neighbours' },
];
