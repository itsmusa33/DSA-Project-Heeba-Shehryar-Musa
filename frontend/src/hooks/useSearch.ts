import { useCallback, useEffect, useState } from 'react';
import { ApiError, isAbortError, search } from '../services/searchApi';
import type { SearchParams, SearchResponse } from '../types/search';

export type SearchStatus = 'idle' | 'loading' | 'success' | 'error';

export interface SearchState {
  status: SearchStatus;
  slow: boolean;
  data: SearchResponse | null;
  error: ApiError | null;
  retry: () => void;
}

const SLOW_THRESHOLD_MS = 3_500;

function toApiError(err: unknown): ApiError {
  if (err instanceof ApiError) return err;
  return new ApiError(err instanceof Error ? err.message : 'Unknown error');
}

/** Runs `GET /api/search` whenever the params change. Superseded requests are aborted. */
export function useSearch(params: SearchParams): SearchState {
  const [state, setState] = useState<Omit<SearchState, 'retry'>>({ status: 'idle', slow: false, data: null, error: null });
  const [attempt, setAttempt] = useState(0);
  const { q, mode, page, limit, sort, genre, category } = params;

  useEffect(() => {
    if (!q.trim()) {
      setState({ status: 'idle', slow: false, data: null, error: null });
      return;
    }
    const controller = new AbortController();
    setState((s) => ({ ...s, status: 'loading', slow: false, error: null }));

    const slowTimer = setTimeout(
      () => setState((s) => (s.status === 'loading' ? { ...s, slow: true } : s)),
      SLOW_THRESHOLD_MS,
    );

    search({ q, mode, page, limit, sort, genre, category }, { signal: controller.signal })
      .then((data) => setState({ status: 'success', slow: false, data, error: null }))
      .catch((err) => {
        if (isAbortError(err)) return;
        setState((s) => ({ status: 'error', slow: false, data: s.data, error: toApiError(err) }));
      })
      .finally(() => {
        clearTimeout(slowTimer);
      });

    return () => {
      clearTimeout(slowTimer);
      controller.abort();
    };
  }, [q, mode, page, limit, sort, genre, category, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...state, retry };
}
