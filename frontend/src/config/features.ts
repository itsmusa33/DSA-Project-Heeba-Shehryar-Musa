/**
 * Feature flags for backend modules that are still pending.
 *
 * Defaults are all `true`. Any flag can be switched off from `.env` without a
 * code change, e.g. `VITE_FEATURE_SEMANTIC_SEARCH=false` until the
 * GloVe/FastText embeddings are wired into FastAPI.
 */

export interface FeatureFlags {
  /** Trie-backed `/api/suggest` dropdown under the search box. */
  enableAutocomplete: boolean;
  /** Semantic + Hybrid search modes and expanded-term chips. */
  enableSemanticSearch: boolean;
  /** "Add Game" modal (manual / JSON / TXT) and indexing-status toasts. */
  enableDynamicIndexing: boolean;
  /** "DSA Engine Inspector" drawer (latency SLAs, RAM, barrel grid). */
  enableEngineTelemetry: boolean;
}

function flag(raw: string | undefined, fallback: boolean): boolean {
  if (raw === undefined || raw === '') return fallback;
  return !['false', '0', 'off', 'no'].includes(raw.trim().toLowerCase());
}

const env = import.meta.env;

export const features: Readonly<FeatureFlags> = Object.freeze({
  enableAutocomplete: flag(env.VITE_FEATURE_AUTOCOMPLETE, true),
  enableSemanticSearch: flag(env.VITE_FEATURE_SEMANTIC_SEARCH, true),
  enableDynamicIndexing: flag(env.VITE_FEATURE_DYNAMIC_INDEXING, true),
  enableEngineTelemetry: flag(env.VITE_FEATURE_ENGINE_TELEMETRY, true),
});
