/**
 * searchApi.ts — the ONLY network boundary of the frontend.
 *
 * All search, autocomplete, discovery, dynamic indexing, and dataset
 * operations are served by the Python FastAPI backend (`VITE_API_BASE_URL`).
 *
 * Stale-request cancellation: `search` and `suggest` each own a "channel".
 * Starting a new request on a channel aborts the previous one, so a slow
 * response for "spa" can never overwrite results for "space".
 */
import type {
  DatasetsResponse,
  DiscoverShelvesResponse,
  EngineStats,
  FastApiErrorBody,
  GameDetail,
  IndexingJobAccepted,
  IndexingJobStatus,
  ManualDocumentInput,
  SearchParams,
  SearchResponse,
  SuggestResponse,
} from '../types/search';
import { ApiError, isAbortError } from './apiError';

export { ApiError, isAbortError };

const LOCAL_API_BASE_URL = 'http://localhost:8000';
/** Empty string in production uses relative same-origin `/api/...` paths. */
const DEFAULT_API_BASE_URL = import.meta.env.PROD ? '' : LOCAL_API_BASE_URL;

export const API_BASE_URL: string = (
  import.meta.env.VITE_API_BASE_URL?.trim() || DEFAULT_API_BASE_URL
).replace(/\/+$/, '');

/** Generous timeout to accommodate Render free-tier cold starts (~30–60 s). */
const DEFAULT_TIMEOUT_MS = 65_000;
const SUGGEST_TIMEOUT_MS = 8_000;

export interface RequestOptions {
  /** Optional external signal (e.g. component unmount). */
  signal?: AbortSignal;
}

/* ───────────────────── abort channels ───────────────────── */

type Channel = 'search' | 'suggest';
const channels = new Map<Channel, AbortController>();

function openChannel(channel: Channel, external?: AbortSignal): AbortController {
  channels.get(channel)?.abort();
  const controller = new AbortController();
  channels.set(channel, controller);
  linkSignal(controller, external);
  return controller;
}

function linkSignal(controller: AbortController, external?: AbortSignal): void {
  if (!external) return;
  if (external.aborted) controller.abort();
  else external.addEventListener('abort', () => controller.abort(), { once: true });
}

function closeChannel(channel: Channel, controller: AbortController): void {
  if (channels.get(channel) === controller) channels.delete(channel);
}

/* ───────────────────── HTTP layer ───────────────────── */

function buildUrl(path: string, query?: Record<string, string | number | null | undefined>): string {
  const searchParams = new URLSearchParams();
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== '') searchParams.set(key, String(value));
    }
  }
  const qs = searchParams.toString();
  return `${API_BASE_URL}${path}${qs ? `?${qs}` : ''}`;
}

function readDetail(body: unknown, fallback: string): string {
  const detail = (body as FastApiErrorBody | null)?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) return detail.map((d) => `${d.loc.slice(1).join('.')}: ${d.msg}`).join('; ');
  return fallback;
}

async function http<T>(
  url: string,
  init: RequestInit,
  controller: AbortController = new AbortController(),
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<T> {
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  try {
    const res = await fetch(url, {
      ...init,
      signal: controller.signal,
      headers: { Accept: 'application/json', ...(init.headers ?? {}) },
    });
    const isJson = res.headers.get('content-type')?.includes('application/json');
    const body: unknown = isJson ? await res.json() : await res.text();

    if (!res.ok) {
      const offline = res.status === 502 || res.status === 503 || res.status === 504;
      const fallback = offline
        ? 'The search server is waking up or temporarily unavailable. Please retry in a few seconds.'
        : `HTTP ${res.status} ${res.statusText}`;
      throw new ApiError(readDetail(body, fallback), { status: res.status, offline });
    }
    return body as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (isAbortError(err)) {
      if (timedOut) {
        throw new ApiError(
          'The search server is taking longer than expected to wake up. Please retry in a moment.',
          { offline: true, timedOut: true },
        );
      }
      throw err;
    }
    throw new ApiError(
      'Unable to reach the search server. It may still be starting up—please retry shortly.',
      { offline: true },
    );
  } finally {
    clearTimeout(timer);
  }
}

/* ───────────────────────── public API ───────────────────────── */

/** `GET /api/search` — cancels any in-flight search. */
export async function search(params: SearchParams, opts: RequestOptions = {}): Promise<SearchResponse> {
  const controller = openChannel('search', opts.signal);
  try {
    return await http<SearchResponse>(
      buildUrl('/api/search', {
        q: params.q,
        mode: params.mode,
        page: params.page,
        limit: params.limit,
        sort: params.sort,
        genre: params.genre,
        category: params.category,
      }),
      { method: 'GET' },
      controller,
    );
  } finally {
    closeChannel('search', controller);
  }
}

/** `GET /api/suggest` — backend Trie autocomplete; cancels any in-flight suggestion. */
export async function suggest(prefix: string, opts: RequestOptions = {}): Promise<SuggestResponse> {
  const controller = openChannel('suggest', opts.signal);
  try {
    return await http<SuggestResponse>(
      buildUrl('/api/suggest', { q: prefix }),
      { method: 'GET' },
      controller,
      SUGGEST_TIMEOUT_MS,
    );
  } finally {
    closeChannel('suggest', controller);
  }
}

/** `POST /api/documents/manual` — returns 202 + job id immediately. */
export async function addManualDocument(doc: ManualDocumentInput): Promise<IndexingJobAccepted> {
  return http<IndexingJobAccepted>(buildUrl('/api/documents/manual'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(doc),
  });
}

/** `POST /api/documents/upload` — multipart `.json` (Steam dataset) or `.txt` (+ optional `name`). */
export async function uploadDocument(file: File, name?: string): Promise<IndexingJobAccepted> {
  const form = new FormData();
  form.append('file', file, file.name);
  if (name?.trim()) form.append('name', name.trim());
  return http<IndexingJobAccepted>(buildUrl('/api/documents/upload'), { method: 'POST', body: form }, undefined, 30_000);
}

/** `GET /api/documents/status/{job_id}` */
export async function getJobStatus(jobId: string, opts: RequestOptions = {}): Promise<IndexingJobStatus> {
  const controller = new AbortController();
  linkSignal(controller, opts.signal);
  return http<IndexingJobStatus>(buildUrl(`/api/documents/status/${encodeURIComponent(jobId)}`), { method: 'GET' }, controller);
}

/** `GET /api/stats` */
export async function getStats(opts: RequestOptions = {}): Promise<EngineStats> {
  const controller = new AbortController();
  linkSignal(controller, opts.signal);
  return http<EngineStats>(buildUrl('/api/stats'), { method: 'GET' }, controller);
}

/** `GET /api/discover` — curated homepage discovery shelves. */
export async function getDiscoverShelves(opts: RequestOptions = {}): Promise<DiscoverShelvesResponse> {
  const controller = new AbortController();
  linkSignal(controller, opts.signal);
  return http<DiscoverShelvesResponse>(buildUrl('/api/discover'), { method: 'GET' }, controller);
}

/** `GET /api/games/{app_id}` — full stored dataset record for a single game. */
export async function getGameById(appId: number, opts: RequestOptions = {}): Promise<GameDetail> {
  const controller = new AbortController();
  linkSignal(controller, opts.signal);
  return http<GameDetail>(buildUrl(`/api/games/${encodeURIComponent(String(appId))}`), { method: 'GET' }, controller);
}

/** `GET /api/datasets` — available dataset samples and currently active one. */
export async function getDatasets(opts: RequestOptions = {}): Promise<DatasetsResponse> {
  const controller = new AbortController();
  linkSignal(controller, opts.signal);
  return http<DatasetsResponse>(buildUrl('/api/datasets'), { method: 'GET' }, controller);
}

/** `POST /api/datasets/select` — switch active dataset sample on the backend. */
export async function selectDataset(datasetId: string): Promise<DatasetsResponse> {
  return http<DatasetsResponse>(
    buildUrl('/api/datasets/select'),
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dataset_id: datasetId }),
    },
    undefined,
    120_000,
  );
}
