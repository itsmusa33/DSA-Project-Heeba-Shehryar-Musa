/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_FEATURE_AUTOCOMPLETE?: string;
  readonly VITE_FEATURE_SEMANTIC_SEARCH?: string;
  readonly VITE_FEATURE_DYNAMIC_INDEXING?: string;
  readonly VITE_FEATURE_ENGINE_TELEMETRY?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
