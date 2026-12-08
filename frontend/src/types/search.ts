/**
 * FastAPI JSON contract for the Steam DSA Search Engine.
 *
 * This file is the single source of truth shared between the React UI and the
 * Python backend. Field names intentionally mirror the Python side:
 *   - `app_id` is Steam's integer App ID (the key used by forward_index.json
 *     and every posting `[app_id, title_count, body_count]` in the barrels).
 *   - snake_case is used for game documents (dataset columns), camelCase for
 *     engine/telemetry envelopes, exactly as specified in the contract.
 */

/* ───────────────────────────── Search ───────────────────────────── */

export type SearchMode = 'keyword' | 'semantic' | 'hybrid';

export type SortKey = 'relevance' | 'release_date' | 'positive_ratio' | 'review_count' | 'peak_ccu';

export type MatchType = 'exact' | 'semantic' | 'exact_and_semantic';

/** Query string of `GET /api/search`. */
export interface SearchParams {
  q: string;
  mode: SearchMode;
  /** 1-based page number. */
  page: number;
  limit: number;
  sort: SortKey;
  genre?: string | null;
  category?: string | null;
}

/** One barrel lookup performed while answering the query (`word_id % n_barrels`). */
export interface BarrelAccess {
  token: string;
  wordId: number;
  barrelId: number;
  /** true = served from the in-memory LRU cache, false = parsed from disk. */
  cacheHit: boolean;
}

export interface SearchTelemetry {
  nBarrels: number;
  maxCachedBarrels: number;
  /** Number of barrels resident in the LRU cache after the query finished. */
  cachedBarrelsCount: number;
  barrelsAccessed: BarrelAccess[];
}

export interface MatchDetails {
  /** Sum of `title_count` over the matched terms. */
  title_matches: number;
  /** Sum of `body_count` over the matched terms. */
  body_matches: number;
  /** Normalized tokens (exact and/or semantically expanded) found in this game. */
  matched_terms: string[];
  match_type: MatchType;
}

/** A Steam game document as stored by the backend (dataset columns). */
export interface SteamGame {
  app_id: number;
  name: string;
  short_description: string;
  /** Full stored dataset description, used for body excerpts and on-demand preview. */
  description?: string;
  /** True for documents added dynamically (Manual / JSON / TXT) that have no Steam store page. */
  is_custom?: boolean;
  /** Hotlinked Steam CDN URL. Never copied locally. May be empty for user-added docs. */
  header_image: string;
  /** ISO date `YYYY-MM-DD`. */
  release_date: string;
  /** 0..1 share of positive reviews. */
  positive_ratio: number;
  review_count: number;
  recommendations: number;
  peak_ccu: number;
  genres: string[];
  categories: string[];
  developers: string[];
  publishers: string[];
}

export interface GameResult extends SteamGame {
  /** Normalized 0..1 relevance. */
  relevance_score: number;
  match_details: MatchDetails;
}

/** Alias for `GameResult`. */
export type SearchResult = GameResult;

/** Summary game record returned on discovery shelves. */
export type GameSummary = SteamGame;

/** Full stored dataset record returned by `GET /api/games/{app_id}`. */
export type GameDetail = SteamGame;

/** Response of `GET /api/discover`. */
export interface DiscoverShelvesResponse {
  most_played: GameSummary[];
  highest_rated: GameSummary[];
  most_popular: GameSummary[];
  recently_released: GameSummary[];
}

/* ──────────────────────────── Datasets ───────────────────────────── */

export interface DatasetOption {
  id: string;
  label: string;
  indexed: boolean;
}

/** Response of `GET /api/datasets` and `POST /api/datasets/select`. */
export interface DatasetsResponse {
  active: string;
  totalGames: number;
  datasets: DatasetOption[];
}

/** Response of `GET /api/search`. */
export interface SearchResponse {
  query: string;
  normalizedTokens: string[];
  mode: SearchMode;
  expandedTerms: string[];
  executionTimeMs: number;
  totalResults: number;
  page: number;
  limit: number;
  telemetry: SearchTelemetry;
  results: GameResult[];
}

/* ─────────────────────────── Autocomplete ────────────────────────── */

/** Response of `GET /api/suggest?q={prefix}` (in-memory Trie, SLA < 100 ms). */
export interface SuggestResponse {
  prefix: string;
  latencyMs: number;
  /** 3–5 completions of the prefix, most frequent first. */
  suggestions: string[];
}

/* ───────────────────────── Dynamic indexing ──────────────────────── */

/** Body of `POST /api/documents/manual`. */
export interface ManualDocumentInput {
  app_id?: number;
  name: string;
  short_description: string;
  description: string;
  header_image?: string;
  release_date: string;
  positive_ratio: number;
  review_count: number;
  recommendations: number;
  peak_ccu: number;
  genres: string[];
  categories: string[];
  developers: string[];
  publishers: string[];
}

export type UploadFormat = 'json' | 'txt';

export type JobStatus = 'queued' | 'indexing' | 'completed' | 'failed';

/** HTTP 202 response of `POST /api/documents/manual` and `POST /api/documents/upload`. */
export interface IndexingJobAccepted {
  job_id: string;
  status: JobStatus;
  app_id: number;
}

/** Response of `GET /api/documents/status/{job_id}`. */
export interface IndexingJobStatus {
  job_id: string;
  status: JobStatus;
  app_id: number;
  /** Present once `status === 'completed'`. */
  indexingTimeMs?: number;
  newLexiconTerms?: number;
  barrelsUpdated?: number[];
  /** Present when `status === 'failed'`. */
  error?: string;
}

/* ─────────────────────────────── Stats ───────────────────────────── */

/** Response of `GET /api/stats`. */
export interface EngineStats {
  totalGames: number;
  lexiconSize: number;
  nBarrels: number;
  cachedBarrels: number;
  maxCachedBarrels: number;
  ramUsageMb: number;
  ramLimitMb: number;
  trieReady: boolean;
  embeddingsReady: boolean;
}

/* ─────────────────────────────── Errors ──────────────────────────── */

/** FastAPI's default error body (`HTTPException` / validation errors). */
export interface FastApiErrorBody {
  detail: string | Array<{ loc: Array<string | number>; msg: string; type: string }>;
}
