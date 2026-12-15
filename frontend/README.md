# Steam DSA Search Engine — Frontend

Responsive React + TypeScript + Tailwind CSS frontend for the custom plain-file DSA Search Engine indexing 50,000 Steam games.

## Quick Start

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. By default `.env` sets `VITE_USE_MOCK=true`, so the entire app runs standalone against an in-browser simulation of `tokenizer.py`, `lexicon.py`, 32 inverted-index barrels with an 8-barrel LRU cache, Trie autocomplete, GloVe/FastText expansion, and 3-format dynamic indexing.

To connect to the live Python FastAPI backend (zero UI changes required):

```env
VITE_USE_MOCK=false
VITE_API_BASE_URL=http://localhost:8000
```

## Feature Flags (`src/config/features.ts`)

Any incomplete backend module can be toggled off via `.env`:

| Env Variable | Flag | Default |
| --- | --- | --- |
| `VITE_FEATURE_AUTOCOMPLETE` | `enableAutocomplete` | `true` |
| `VITE_FEATURE_SEMANTIC_SEARCH` | `enableSemanticSearch` | `true` |
| `VITE_FEATURE_DYNAMIC_INDEXING` | `enableDynamicIndexing` | `true` |
| `VITE_FEATURE_ENGINE_TELEMETRY` | `enableEngineTelemetry` | `true` |

## Folder Structure

```text
frontend/
├── .env / .env.example
├── index.html
├── package.json
├── vite.config.ts
└── src/
    ├── config/
    │   ├── constants.ts        # Engine constants (32 barrels, 8 LRU slots, SLAs) & Steam facets
    │   └── features.ts         # Feature flags for pending backend modules
    ├── types/
    │   └── search.ts           # Exact FastAPI JSON contract (app_id everywhere)
    ├── services/
    │   ├── searchApi.ts        # 100% of network calls (fetch + AbortController + mock switch)
    │   ├── tokenizer.ts        # 1:1 TypeScript mirror of backend/indexing/tokenizer.py
    │   ├── mockData.ts         # 31 realistic Steam games + semantic neighbours
    │   ├── mockEngine.ts       # In-memory lexicon, forward/inverted barrels, LRU cache & Trie
    │   ├── steamDataset.ts     # FronkonGames JSON parser + sample generator
    │   └── apiError.ts         # Typed ApiError & AbortError helpers
    ├── hooks/
    │   ├── useSearch.ts        # Cancellable search state
    │   ├── useAutocomplete.ts  # 75 ms debounced Trie suggestions
    │   ├── useEngineStats.ts   # Periodic /api/stats polling
    │   ├── useIndexingJobs.ts  # Non-blocking background job submission & status polling
    │   └── useDebouncedValue.ts
    ├── components/
    │   ├── SearchBar.tsx       # WAI-ARIA combobox + keyboard-navigable Trie dropdown
    │   ├── ModeToggle.tsx      # Keyword / Semantic / Hybrid toggle + expandedTerms chips
    │   ├── ResultCard.tsx      # Steam hotlink cover, highlights, match pill, metadata
    │   ├── GameImage.tsx       # Steam CDN hotlink with built-in fallback banner
    │   ├── Highlight.tsx       # Accent- and apostrophe-aware token highlighter
    │   ├── FilterSidebar.tsx   # Genre & category facets
    │   ├── SortSelect.tsx      # Relevance / Release Date / Positive Ratio / Reviews / Peak CCU
    │   ├── Pagination.tsx      # Accessible pagination bar
    │   ├── ResultSkeleton.tsx  # Loading skeletons
    │   ├── EmptyState.tsx      # Zero-results state with lexicon diagnostics
    │   ├── OfflineBanner.tsx   # Offline API retry banner
    │   ├── AddGameModal.tsx    # 3-format dynamic indexing (Manual, JSON, TXT)
    │   ├── IndexingToasts.tsx  # Non-blocking background job status toasts
    │   ├── EngineInspector.tsx # Collapsible Viva Demo drawer (SLAs, RAM, 32-barrel grid)
    │   ├── BarrelGrid.tsx      # 32-barrel visual LRU hit / disk load grid
    │   └── Footer.tsx          # Steam & Fronkon Games attribution
    ├── utils/format.ts
    ├── App.tsx
    ├── index.css
    └── main.tsx
```

## FastAPI Integration Checklist

### 1. Exact CORS Configuration

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Steam DSA Search Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Accept", "Content-Type"],
)
```

### 2. Route Signatures Matching `src/types/search.ts`

```python
from typing import Literal, Optional
from fastapi import BackgroundTasks, File, Form, Query, UploadFile, status
from pydantic import BaseModel, Field

class ManualDocumentIn(BaseModel):
    app_id: Optional[int] = None
    name: str
    short_description: str = ""
    description: str = ""
    header_image: Optional[str] = None
    release_date: str
    positive_ratio: float = Field(ge=0.0, le=1.0)
    review_count: int = Field(ge=0)
    recommendations: int = Field(ge=0)
    peak_ccu: int = Field(ge=0)
    genres: list[str] = []
    categories: list[str] = []
    developers: list[str] = []
    publishers: list[str] = []

@app.get("/api/search")
def api_search(
    q: str = Query(..., min_length=1),
    mode: Literal["keyword", "semantic", "hybrid"] = "hybrid",
    page: int = Query(1, ge=1),
    limit: int = Query(12, ge=1, le=50),
    sort: Literal["relevance", "release_date", "positive_ratio", "review_count", "peak_ccu"] = "relevance",
    genre: Optional[str] = None,
    category: Optional[str] = None,
): ...

@app.get("/api/suggest")
def api_suggest(q: str = Query(..., min_length=1)): ...

@app.post("/api/documents/manual", status_code=status.HTTP_202_ACCEPTED)
def api_add_manual(doc: ManualDocumentIn, background_tasks: BackgroundTasks): ...

@app.post("/api/documents/upload", status_code=status.HTTP_202_ACCEPTED)
async def api_upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
): ...

@app.get("/api/documents/status/{job_id}")
def api_job_status(job_id: str): ...

@app.get("/api/stats")
def api_stats(): ...
```

### 3. Contract Notes
- Always return integer `app_id` (never stringified) to match `forward_index.json` and barrel postings.
- `POST /api/documents/manual` and `POST /api/documents/upload` must return HTTP `202 Accepted` immediately with `{ "job_id", "status": "indexing", "app_id" }` and update barrels in a background task/thread so search remains non-blocking.
- `GET /api/search` should record each `word_id % n_barrels` lookup (`cacheHit: True/False`) before returning so the Viva Demo `EngineInspector` drawer renders real LRU cache hits vs disk loads.
