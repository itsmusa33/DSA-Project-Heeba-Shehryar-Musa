import { ChevronDown, Loader2, Moon, Sun } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { AddGameModal } from './components/AddGameModal';
import { DiscoverHome } from './components/DiscoverHome';
import { EmptyState } from './components/EmptyState';
import { Footer } from './components/Footer';
import { GameDetailView } from './components/GameDetailView';
import { IndexingToasts } from './components/IndexingToasts';
import { OfflineBanner } from './components/OfflineBanner';
import { Pagination } from './components/Pagination';
import { ResultCard } from './components/ResultCard';
import { ResultSkeleton } from './components/ResultSkeleton';
import { SearchBar } from './components/SearchBar';
import { SortSelect } from './components/SortSelect';
import { UI } from './config/constants';
import { features } from './config/features';
import { useDiscover } from './hooks/useDiscover';
import { useIndexingJobs } from './hooks/useIndexingJobs';
import { useSearch } from './hooks/useSearch';
import { useTheme } from './hooks/useTheme';
import { getDatasets, isAbortError, selectDataset } from './services/searchApi';
import type { DatasetsResponse, GameResult, GameSummary, SearchMode, SortKey } from './types/search';
import { cn, formatNumber } from './utils/format';

const DEFAULT_MODE: SearchMode = features.enableSemanticSearch ? 'hybrid' : 'keyword';

interface ActiveDetail {
  game: GameSummary;
  matchedTerms: string[];
}

export default function App() {
  const { theme, toggle: toggleTheme } = useTheme();
  const [input, setInput] = useState('');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<SortKey>('relevance');
  const [page, setPage] = useState(1);
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [selected, setSelected] = useState<ActiveDetail | null>(null);
  const [datasets, setDatasets] = useState<DatasetsResponse | null>(null);
  const [switchingDataset, setSwitchingDataset] = useState(false);

  const hasSearched = query.trim().length > 0;

  const { data: shelves, loading: discoverLoading, slow: discoverSlow, error: discoverError, refresh: refreshDiscover } = useDiscover();
  const { status, slow: searchSlow, data, error: searchError, retry } = useSearch({
    q: query,
    mode: DEFAULT_MODE,
    page,
    limit: UI.PAGE_SIZE,
    sort,
  });

  const [datasetAttempt, setDatasetAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getDatasets({ signal: controller.signal })
      .then((res) => setDatasets(res))
      .catch((err) => {
        if (!isAbortError(err)) {
          // Ignore when backend is offline; offline banner handles retry
        }
      });
    return () => controller.abort();
  }, [datasetAttempt]);

  const { jobs, submit: submitJob, dismiss: dismissJob } = useIndexingJobs(() => {
    refreshDiscover();
  });

  const runSearch = useCallback((nextQuery: string) => {
    const trimmed = nextQuery.trim();
    if (!trimmed) return;
    setSelected(null);
    setInput(trimmed);
    setQuery(trimmed);
    setPage(1);
    window.scrollTo({ top: 0 });
  }, []);

  const resetToHome = useCallback(() => {
    setSelected(null);
    setInput('');
    setQuery('');
    setSort('relevance');
    setPage(1);
    window.scrollTo({ top: 0 });
  }, []);

  const handleSort = useCallback((next: SortKey) => {
    setSort(next);
    setPage(1);
  }, []);

  const handlePage = useCallback((next: number) => {
    setPage(next);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  const openFromDiscover = useCallback((game: GameSummary) => {
    setSelected({ game, matchedTerms: [] });
    window.scrollTo({ top: 0 });
  }, []);

  const openFromResult = useCallback((game: GameResult) => {
    setSelected({ game, matchedTerms: game.match_details.matched_terms });
    window.scrollTo({ top: 0 });
  }, []);

  const handleDatasetChange = useCallback(
    async (nextId: string) => {
      if (!datasets || nextId === datasets.active || switchingDataset) return;
      setSwitchingDataset(true);
      try {
        const updated = await selectDataset(nextId);
        setDatasets(updated);
        setSelected(null);
        refreshDiscover();
        if (hasSearched) {
          setPage(1);
          retry();
        }
      } catch {
        // Keep current selection if switch fails
      } finally {
        setSwitchingDataset(false);
      }
    },
    [datasets, switchingDataset, refreshDiscover, hasSearched, retry],
  );

  const totalPages = data ? Math.max(1, Math.ceil(data.totalResults / data.limit)) : 1;
  const isLoading = status === 'loading';
  const isWaking = (hasSearched && searchSlow) || (!hasSearched && discoverSlow);
  const offlineError = searchError?.offline ? searchError : discoverError?.offline ? discoverError : null;

  const handleRetry = useCallback(() => {
    if (!datasets) setDatasetAttempt((n) => n + 1);
    if (hasSearched) retry();
    else refreshDiscover();
  }, [datasets, hasSearched, retry, refreshDiscover]);

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-btn-bg focus:px-3 focus:py-1.5 focus:text-xs focus:font-medium focus:text-btn-fg"
      >
        Skip to content
      </a>

      {offlineError ? (
        <OfflineBanner
          message={offlineError.message}
          onRetry={handleRetry}
          retrying={hasSearched ? isLoading : discoverLoading}
        />
      ) : isWaking ? (
        <OfflineBanner
          variant="waking"
          message="First load can take 30–60 seconds while the server starts."
        />
      ) : null}

      {/* Full-Width 3-Zone Sticky Header */}
      <header className="sticky top-0 z-30 w-full border-b border-hairline bg-canvas/95 px-5 py-3.5 backdrop-blur-sm sm:px-8">
        <div className="grid w-full grid-cols-[1fr_auto] items-center gap-4 md:grid-cols-[1fr_minmax(0,40rem)_1fr]">
          <button
            type="button"
            onClick={resetToHome}
            className="justify-self-start text-[15px] font-semibold tracking-tight text-ink transition-opacity hover:opacity-75"
            aria-label="steamindex home"
          >
            steamindex
          </button>

          <div className="order-3 col-span-2 w-full md:order-2 md:col-span-1">
            <SearchBar
              value={input}
              onChange={setInput}
              onSubmit={runSearch}
              compact
              loading={isLoading}
              autocompleteEnabled={features.enableAutocomplete}
            />
          </div>

          <div className="order-2 flex items-center gap-2.5 justify-self-end md:order-3">
            {datasets && datasets.datasets.length > 1 && (
              <div className="relative inline-flex items-center">
                <select
                  value={datasets.active}
                  disabled={switchingDataset}
                  onChange={(e) => void handleDatasetChange(e.target.value)}
                  aria-label="Select dataset"
                  className="cursor-pointer appearance-none rounded-md border border-hairline bg-surface py-1.5 pl-2.5 pr-7 text-xs font-medium text-ink transition-colors hover:border-hairline-strong focus:outline-none disabled:cursor-wait disabled:opacity-50"
                >
                  {datasets.datasets.map((d) => (
                    <option key={d.id} value={d.id} className="bg-surface text-ink">
                      {d.label}
                    </option>
                  ))}
                </select>
                {switchingDataset ? (
                  <Loader2 className="pointer-events-none absolute right-2 h-3.5 w-3.5 animate-spin text-ink-muted" aria-hidden />
                ) : (
                  <ChevronDown className="pointer-events-none absolute right-2 h-3.5 w-3.5 text-ink-muted" aria-hidden />
                )}
              </div>
            )}
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-md p-1.5 text-ink-muted transition-colors hover:bg-surface-hover hover:text-ink"
              aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              title={theme === 'dark' ? 'Light mode' : 'Dark mode'}
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" aria-hidden /> : <Moon className="h-4 w-4" aria-hidden />}
            </button>
            {features.enableDynamicIndexing && (
              <button type="button" onClick={() => setAddModalOpen(true)} className="btn-secondary">
                Add game
              </button>
            )}
          </div>
        </div>
      </header>

      <main id="main-content" className="flex flex-1 flex-col">
        {selected ? (
          <GameDetailView
            initialGame={selected.game}
            matchedTerms={selected.matchedTerms}
            backLabel={hasSearched ? 'Back to results' : 'Back to discover'}
            onBack={() => setSelected(null)}
          />
        ) : !hasSearched ? (
          <DiscoverHome
            shelves={shelves}
            loading={discoverLoading}
            onSelectGame={openFromDiscover}
            onQuickSearch={runSearch}
          />
        ) : (
          /* PlayStation Store Search Grid */
          <section aria-label="Search results" className="mx-auto w-full max-w-7xl flex-1 px-5 pb-16 pt-7 sm:px-8">
            <div className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-hairline pb-3.5">
              <p className="text-xs tabular-nums text-ink-muted">
                {data ? (
                  <>
                    {formatNumber(data.totalResults)} result{data.totalResults === 1 ? '' : 's'} for &ldquo;{data.query}&rdquo;
                  </>
                ) : isLoading ? (
                  <>Searching for &ldquo;{query}&rdquo;…</>
                ) : (
                  <>Results for &ldquo;{query}&rdquo;</>
                )}
              </p>
              <SortSelect value={sort} onChange={handleSort} />
            </div>

            {searchError && !searchError.offline && (
              <div role="alert" className="mb-6 rounded-md border border-hairline bg-surface p-4 text-xs text-ink">
                <p className="font-medium text-rating-bad">Search failed</p>
                <p className="mt-1 text-ink-muted">{searchError.message}</p>
                <button type="button" onClick={retry} className="btn-secondary mt-3">
                  Retry
                </button>
              </div>
            )}

            {isLoading && !data ? (
              <ResultSkeleton />
            ) : data && data.results.length === 0 ? (
              <EmptyState query={data.query} />
            ) : data ? (
              <div className={cn('transition-opacity', isLoading && 'opacity-50')}>
                <div className="grid grid-cols-1 gap-x-6 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
                  {data.results.map((game) => (
                    <ResultCard key={game.app_id} game={game} onSelect={openFromResult} />
                  ))}
                </div>
                <div className="mt-10">
                  <Pagination page={data.page} totalPages={totalPages} onPage={handlePage} />
                </div>
              </div>
            ) : null}
          </section>
        )}
      </main>

      <Footer />

      {features.enableDynamicIndexing && (
        <AddGameModal open={addModalOpen} onClose={() => setAddModalOpen(false)} onSubmit={submitJob} />
      )}

      {features.enableDynamicIndexing && (
        <IndexingToasts jobs={jobs} onDismiss={dismissJob} onSearchGame={runSearch} />
      )}
    </div>
  );
}
