import { useEffect, useState } from 'react';
import { UI } from '../config/constants';
import { isAbortError, suggest } from '../services/searchApi';
import { normalizePrefix, trailingFragment } from '../utils/format';
import { useDebouncedValue } from './useDebouncedValue';

export interface AutocompleteState {
  /** Raw trailing fragment the suggestions complete. */
  fragment: string;
  suggestions: string[];
  latencyMs: number | null;
}

/**
 * Trie autocomplete for the word currently being typed.
 * Debounced (75 ms); stale requests are aborted inside searchApi.suggest.
 */
export function useAutocomplete(input: string, enabled: boolean, onLatency?: (ms: number) => void): AutocompleteState {
  const fragment = enabled ? trailingFragment(input) : '';
  const debounced = useDebouncedValue(fragment, UI.AUTOCOMPLETE_DEBOUNCE_MS);
  const [state, setState] = useState<AutocompleteState>({ fragment: '', suggestions: [], latencyMs: null });

  useEffect(() => {
    if (!debounced || normalizePrefix(debounced).length < UI.MIN_SUGGEST_PREFIX) {
      setState((s) => ({ ...s, fragment: '', suggestions: [] }));
      return;
    }
    let alive = true;
    suggest(debounced)
      .then((res) => {
        if (!alive) return;
        setState({ fragment: debounced, suggestions: res.suggestions.slice(0, 5), latencyMs: res.latencyMs });
        onLatency?.(res.latencyMs);
      })
      .catch((err) => {
        if (alive && !isAbortError(err)) setState((s) => ({ ...s, fragment: '', suggestions: [] }));
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  // Hide suggestions that no longer extend what the user is typing right now.
  const current = normalizePrefix(fragment);
  const suggestions = current ? state.suggestions.filter((s) => s.startsWith(current) && s !== current) : [];
  return { fragment, suggestions, latencyMs: state.latencyMs };
}
