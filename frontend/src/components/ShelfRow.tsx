import { ChevronLeft, ChevronRight } from 'lucide-react';
import { Fragment, useRef } from 'react';
import type { GameSummary } from '../types/search';
import { cn, formatCompact, formatDate, ratingColor } from '../utils/format';
import { GameImage } from './GameImage';

export type ShelfMetric = 'peak_ccu' | 'positive_ratio' | 'popularity' | 'release_date';

interface ShelfRowProps {
  title: string;
  games: GameSummary[];
  metric: ShelfMetric;
  onSelect: (game: GameSummary) => void;
}

export function ShelfRow({ title, games, metric, onSelect }: ShelfRowProps) {
  const scrollerRef = useRef<HTMLDivElement>(null);

  if (games.length === 0) return null;

  const scroll = (dir: -1 | 1) => {
    const el = scrollerRef.current;
    if (!el) return;
    el.scrollBy({ left: dir * Math.max(el.clientWidth * 0.78, 300), behavior: 'smooth' });
  };

  return (
    <section aria-label={title} className="space-y-3.5">
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-lg font-semibold tracking-tight text-ink">{title}</h2>
        <div className="hidden items-center gap-1 sm:flex">
          <button
            type="button"
            onClick={() => scroll(-1)}
            aria-label={`Scroll ${title} left`}
            className="rounded-md border border-hairline p-1.5 text-ink-muted transition-colors hover:border-hairline-strong hover:text-ink"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden />
          </button>
          <button
            type="button"
            onClick={() => scroll(1)}
            aria-label={`Scroll ${title} right`}
            className="rounded-md border border-hairline p-1.5 text-ink-muted transition-colors hover:border-hairline-strong hover:text-ink"
          >
            <ChevronRight className="h-4 w-4" aria-hidden />
          </button>
        </div>
      </div>

      <div
        ref={scrollerRef}
        className="no-scrollbar flex gap-5 overflow-x-auto scroll-smooth pb-1"
      >
        {games.map((game) => (
          <ShelfTile key={game.app_id} game={game} metric={metric} onSelect={onSelect} />
        ))}
      </div>
    </section>
  );
}

function ShelfTile({
  game,
  metric,
  onSelect,
}: {
  game: GameSummary;
  metric: ShelfMetric;
  onSelect: (game: GameSummary) => void;
}) {
  const pct = Math.round(game.positive_ratio * 100);
  const parts: Array<{ key: string; node: React.ReactNode }> = [];

  if (game.review_count > 0) {
    parts.push({
      key: 'rating',
      node: (
        <span>
          <span className={cn('font-medium', ratingColor(game.positive_ratio, game.review_count))}>{pct}%</span> positive
        </span>
      ),
    });
  }

  if (metric === 'peak_ccu' && game.peak_ccu > 0) {
    parts.push({ key: 'peak', node: <span>{formatCompact(game.peak_ccu)} peak</span> });
  } else if (metric === 'release_date') {
    const d = formatDate(game.release_date);
    if (d) parts.push({ key: 'date', node: <span>{d}</span> });
  } else if (metric === 'popularity') {
    const count = game.recommendations || game.review_count;
    if (count > 0) {
      parts.push({
        key: 'pop',
        node: <span>{formatCompact(count)} {game.recommendations ? 'recs' : 'reviews'}</span>,
      });
    }
  } else if (game.review_count > 0) {
    parts.push({ key: 'reviews', node: <span>{formatCompact(game.review_count)} reviews</span> });
  }

  if (parts.length === 0) {
    const d = formatDate(game.release_date);
    if (d) parts.push({ key: 'fallback-date', node: <span>{d}</span> });
  }

  return (
    <button
      type="button"
      onClick={() => onSelect(game)}
      className="group w-[260px] shrink-0 cursor-pointer text-left focus-visible:rounded-md sm:w-[280px]"
    >
      <GameImage src={game.header_image} name={game.name} hoverZoom />
      <h3 className="mt-2.5 truncate text-[15px] font-semibold tracking-tight text-ink group-hover:underline group-hover:decoration-ink-muted group-hover:underline-offset-[3px]">
        {game.name}
      </h3>
      {parts.length > 0 && (
        <p className="mt-0.5 flex items-center gap-x-1.5 truncate text-xs tabular-nums text-ink-muted">
          {parts.map((p, i) => (
            <Fragment key={p.key}>
              {i > 0 && <span aria-hidden className="text-ink-faint">·</span>}
              {p.node}
            </Fragment>
          ))}
        </p>
      )}
    </button>
  );
}
