import { Fragment } from 'react';
import type { DiscoverShelvesResponse, GameSummary } from '../types/search';
import { ShelfRow } from './ShelfRow';

const QUICK_QUERIES = ['space', 'survival', 'puzzle', 'strategy', 'horror'] as const;

interface DiscoverHomeProps {
  shelves: DiscoverShelvesResponse | null;
  loading: boolean;
  onSelectGame: (game: GameSummary) => void;
  onQuickSearch: (query: string) => void;
}

/**
 * PlayStation Store-inspired discovery homepage anchored near the top of the
 * viewport with four horizontal scrollable shelves.
 */
export function DiscoverHome({ shelves, loading, onSelectGame, onQuickSearch }: DiscoverHomeProps) {
  return (
    <div className="mx-auto w-full max-w-7xl px-5 pb-16 pt-8 sm:px-8">
      <div className="mb-8 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 border-b border-hairline pb-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink sm:text-2xl">Discover Steam</h1>
          <p className="mt-0.5 text-sm text-ink-muted">Browse top titles or search 50,000 games from Steam.</p>
        </div>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-faint">
          <span>Popular searches:</span>
          {QUICK_QUERIES.map((q, i) => (
            <Fragment key={q}>
              {i > 0 && <span aria-hidden>·</span>}
              <button
                type="button"
                onClick={() => onQuickSearch(q)}
                className="text-ink-muted transition-colors hover:text-ink hover:underline hover:underline-offset-[3px]"
              >
                {q}
              </button>
            </Fragment>
          ))}
        </div>
      </div>

      {loading && !shelves ? (
        <DiscoverSkeleton />
      ) : shelves ? (
        <div className="space-y-10">
          <ShelfRow title="Most Played" games={shelves.most_played} metric="peak_ccu" onSelect={onSelectGame} />
          <ShelfRow title="Highest Rated" games={shelves.highest_rated} metric="positive_ratio" onSelect={onSelectGame} />
          <ShelfRow title="Most Popular" games={shelves.most_popular} metric="popularity" onSelect={onSelectGame} />
          <ShelfRow title="Recently Released" games={shelves.recently_released} metric="release_date" onSelect={onSelectGame} />
        </div>
      ) : null}
    </div>
  );
}

function DiscoverSkeleton() {
  return (
    <div className="space-y-10" role="status" aria-live="polite" aria-label="Loading games">
      {Array.from({ length: 3 }, (_, row) => (
        <div key={row} className="space-y-3.5">
          <div className="h-5 w-36 animate-pulse rounded bg-surface-hover" />
          <div className="flex gap-5 overflow-hidden">
            {Array.from({ length: 5 }, (_, i) => (
              <div key={i} className="w-[260px] shrink-0 animate-pulse sm:w-[280px]">
                <div className="aspect-[460/215] w-full rounded-md bg-neutral-200 dark:bg-neutral-800" />
                <div className="mt-2.5 h-4 w-3/4 rounded bg-surface-hover" />
                <div className="mt-1.5 h-3 w-1/2 rounded bg-surface-hover" />
              </div>
            ))}
          </div>
        </div>
      ))}
      <span className="sr-only">Loading discovery shelves…</span>
    </div>
  );
}
