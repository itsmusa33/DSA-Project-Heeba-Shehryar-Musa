import { Fragment } from 'react';
import type { GameResult } from '../types/search';
import { cn, formatCompact, formatDate, formatNumber, pickSnippet, ratingColor } from '../utils/format';
import { GameImage } from './GameImage';
import { Highlight } from './Highlight';

interface ResultCardProps {
  game: GameResult;
  onSelect: (game: GameResult) => void;
}

/**
 * Image-first PlayStation Store search grid tile. Clicking opens the internal
 * Game Detail View while preserving search query and pagination state.
 */
export function ResultCard({ game, onSelect }: ResultCardProps) {
  const terms = game.match_details.matched_terms;
  const release = formatDate(game.release_date);
  const pct = Math.round(game.positive_ratio * 100);
  const snippet = pickSnippet(game.short_description, game.description, terms);

  const metaParts: Array<{ key: string; node: React.ReactNode }> = [];
  if (game.review_count > 0) {
    metaParts.push({
      key: 'rating',
      node: (
        <span>
          <span className={cn('font-medium', ratingColor(game.positive_ratio, game.review_count))}>{pct}%</span> positive
        </span>
      ),
    });
    metaParts.push({
      key: 'reviews',
      node: <span title={`${formatNumber(game.review_count)} reviews`}>{formatCompact(game.review_count)} reviews</span>,
    });
  }
  if (release) metaParts.push({ key: 'date', node: <span>{release}</span> });

  return (
    <article aria-labelledby={`game-${game.app_id}`}>
      <button
        type="button"
        onClick={() => onSelect(game)}
        className="group flex w-full cursor-pointer flex-col text-left focus-visible:rounded-md"
      >
        <GameImage src={game.header_image} name={game.name} hoverZoom />

        <h3
          id={`game-${game.app_id}`}
          className="mt-3 truncate text-[15px] font-semibold leading-snug tracking-tight text-ink group-hover:underline group-hover:decoration-ink-muted group-hover:underline-offset-[3px]"
        >
          <Highlight text={game.name} terms={terms} />
        </h3>

        {metaParts.length > 0 && (
          <p className="mt-1 flex flex-wrap items-center gap-x-1.5 text-xs tabular-nums text-ink-muted">
            {metaParts.map((part, i) => (
              <Fragment key={part.key}>
                {i > 0 && <span aria-hidden className="text-ink-faint">·</span>}
                {part.node}
              </Fragment>
            ))}
          </p>
        )}

        {snippet && (
          <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-ink-body">
            <Highlight text={snippet} terms={terms} />
          </p>
        )}
      </button>
    </article>
  );
}
