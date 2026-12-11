import { useCallback, useEffect, useState } from 'react';
import { ApiError, getDiscoverShelves, isAbortError } from '../services/searchApi';
import type { DiscoverShelvesResponse } from '../types/search';

const SLOW_THRESHOLD_MS = 3_500;

export function useDiscover() {
  const [data, setData] = useState<DiscoverShelvesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [slow, setSlow] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setSlow(false);
    setError(null);

    const slowTimer = setTimeout(() => setSlow(true), SLOW_THRESHOLD_MS);

    getDiscoverShelves({ signal: controller.signal })
      .then((res) => {
        setData(res);
        setLoading(false);
        setSlow(false);
      })
      .catch((err) => {
        if (isAbortError(err)) return;
        setError(err instanceof ApiError ? err : new ApiError(err instanceof Error ? err.message : 'Failed to load shelves'));
        setLoading(false);
        setSlow(false);
      })
      .finally(() => {
        clearTimeout(slowTimer);
      });

    return () => {
      clearTimeout(slowTimer);
      controller.abort();
    };
  }, [attempt]);

  const refresh = useCallback(() => setAttempt((n) => n + 1), []);

  return { data, loading, slow, error, refresh };
}
