import { ArrowLeft } from 'lucide-react';
import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { getGameById, isAbortError } from '../services/searchApi';
import type { GameDetail, GameSummary } from '../types/search';
import { cleanDescription, formatDate, formatNumber, steamHeroImageCandidates } from '../utils/format';
import { Highlight } from './Highlight';

interface GameDetailViewProps {
  initialGame: GameSummary;
  matchedTerms?: string[];
  backLabel: string;
  onBack: () => void;
}

/**
 * Full-page PlayStation Store-inspired Game Detail View:
 * - Atmospheric hero with darkened header_image backdrop, multi-stop scrims,
 *   overlayed title, key stats, short description, and "Open on Steam ↗" CTA.
 * - Full stored dataset description + quiet structured metadata below.
 */
export function GameDetailView({ initialGame, matchedTerms = [], backLabel, onBack }: GameDetailViewProps) {
  const [game, setGame] = useState<GameDetail>(initialGame);
  const [imgIdx, setImgIdx] = useState(0);
  const [heroLoaded, setHeroLoaded] = useState(false);
  const heroImgRef = useRef<HTMLImageElement>(null);

  const heroCandidates = useMemo(
    () => steamHeroImageCandidates(game.app_id, game.header_image, game.is_custom),
    [game.app_id, game.header_image, game.is_custom],
  );
  const heroSrc = heroCandidates[imgIdx];

  useEffect(() => {
    setGame(initialGame);
    setImgIdx(0);
    setHeroLoaded(false);
    const controller = new AbortController();
    getGameById(initialGame.app_id, { signal: controller.signal })
      .then((full) => setGame(full))
      .catch((err) => {
        if (!isAbortError(err)) {
          // Keep initialGame if detail fetch fails
        }
      });
    return () => controller.abort();
  }, [initialGame]);

  // Restart the candidate list whenever a different game is shown.
  useEffect(() => {
    setImgIdx(0);
    setHeroLoaded(false);
  }, [game.app_id]);

  useEffect(() => {
    setHeroLoaded(false);
    const img = heroImgRef.current;
    if (img && img.complete && img.naturalWidth > 0) {
      setHeroLoaded(true);
    }
  }, [heroSrc]);

  const storeUrl = `https://store.steampowered.com/app/${game.app_id}`;
  const release = formatDate(game.release_date);
  const pct = Math.round(game.positive_ratio * 100);
  const heroRatingCls =
    game.review_count === 0
      ? 'text-white/85'
      : pct >= 70
        ? 'text-[#4ADE80]'
        : pct >= 40
          ? 'text-[#FBBF24]'
          : 'text-[#F87171]';

  const kicker = [game.developers[0], game.publishers[0], release].filter(Boolean);

  const stats: Array<{ key: string; node: React.ReactNode }> = [];
  if (game.review_count > 0) {
    stats.push({
      key: 'rating',
      node: (
        <span>
          <span className={`font-semibold ${heroRatingCls}`}>{pct}%</span> Positive
        </span>
      ),
    });
    stats.push({ key: 'reviews', node: <span>{formatNumber(game.review_count)} Reviews</span> });
  }
  if (game.peak_ccu > 0) {
    stats.push({ key: 'peak', node: <span>{formatNumber(game.peak_ccu)} Peak Players</span> });
  }

  const shortClean = cleanDescription(game.short_description);
  const fullClean = cleanDescription(game.description ?? '');
  const heroSummary = shortClean || (fullClean ? `${fullClean.slice(0, 260)}${fullClean.length > 260 ? '…' : ''}` : '');
  const paragraphs = (fullClean || shortClean).split(/\n\n+/).filter(Boolean);

  return (
    <div className="mx-auto w-full max-w-6xl px-5 pb-16 pt-6 sm:px-8">
      <div className="mb-5">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-ink-muted transition-colors hover:text-ink"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden />
          <span>{backLabel}</span>
        </button>
      </div>

      {/* Hero Section with Atmospheric Backdrop & Overlayed Description */}
      <section className="relative flex min-h-[380px] w-full items-end overflow-hidden rounded-xl bg-neutral-950 sm:min-h-[440px]">
        {heroSrc && (
          <img
            ref={heroImgRef}
            src={heroSrc}
            alt=""
            aria-hidden
            referrerPolicy="no-referrer"
            onLoad={() => setHeroLoaded(true)}
            onError={() => {
              setHeroLoaded(false);
              setImgIdx((i) => i + 1);
            }}
            className={`absolute inset-0 h-full w-full object-cover object-center transition-opacity duration-500 ease-out ${
              heroLoaded ? 'opacity-80' : 'opacity-0'
            }`}
          />
        )}
        <div
          aria-hidden
          className="absolute inset-0 bg-gradient-to-t from-black/95 via-black/75 to-black/25"
        />
        <div
          aria-hidden
          className="absolute inset-0 bg-gradient-to-r from-black/90 via-black/55 to-transparent"
        />

        <div className="relative z-10 max-w-3xl p-6 text-white sm:p-10">
          {kicker.length > 0 && (
            <p className="text-xs uppercase tracking-wider text-white/75">{kicker.join(' · ')}</p>
          )}

          <h1 className="mt-1.5 text-3xl font-bold tracking-tight text-white sm:text-4xl">{game.name}</h1>

          {stats.length > 0 && (
            <p className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm tabular-nums text-white/85">
              {stats.map((s, i) => (
                <Fragment key={s.key}>
                  {i > 0 && <span aria-hidden className="text-white/40">·</span>}
                  {s.node}
                </Fragment>
              ))}
            </p>
          )}

          {heroSummary && (
            <p className="mt-4 max-w-2xl text-sm leading-relaxed text-white/90 sm:text-base">{heroSummary}</p>
          )}

          <div className="mt-6 flex items-center gap-4">
            {!game.is_custom ? (
              <a
                href={storeUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-md bg-white px-4 py-2.5 text-sm font-semibold text-neutral-950 transition-colors hover:bg-neutral-200"
              >
                Open on Steam ↗
              </a>
            ) : (
              <span className="text-xs font-medium text-white/70">Added locally to index</span>
            )}
          </div>
        </div>
      </section>

      {/* Full Stored Dataset Description & Metadata Below Hero */}
      <section className="mx-auto mt-8 grid max-w-5xl grid-cols-1 gap-10 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <h2 className="text-base font-semibold tracking-tight text-ink">About this game</h2>
          {paragraphs.length > 0 ? (
            <div className="mt-3.5 space-y-4 text-sm leading-relaxed text-ink-body sm:text-[15px]">
              {paragraphs.map((p, i) => (
                <p key={i}>
                  <Highlight text={p} terms={matchedTerms} />
                </p>
              ))}
            </div>
          ) : (
            <p className="mt-3 text-sm text-ink-muted">No full description stored for this record.</p>
          )}
        </div>

        <aside aria-label="Game metadata" className="lg:col-span-1">
          <dl className="divide-y divide-hairline border-t border-hairline text-sm">
            {game.developers.length > 0 && <MetaRow label="Developers" value={game.developers.join(', ')} />}
            {game.publishers.length > 0 && <MetaRow label="Publishers" value={game.publishers.join(', ')} />}
            {release && <MetaRow label="Release Date" value={release} tabular />}
            {game.recommendations > 0 && (
              <MetaRow label="Recommendations" value={formatNumber(game.recommendations)} tabular />
            )}
            {game.genres.length > 0 && <MetaRow label="Genres" value={game.genres.join(' · ')} />}
            {game.categories.length > 0 && <MetaRow label="Categories" value={game.categories.join(' · ')} />}
          </dl>
        </aside>
      </section>
    </div>
  );
}

function MetaRow({ label, value, tabular = false }: { label: string; value: string; tabular?: boolean }) {
  return (
    <div className="py-3">
      <dt className="text-xs text-ink-faint">{label}</dt>
      <dd className={`mt-1 text-sm text-ink-body ${tabular ? 'tabular-nums' : ''}`}>{value}</dd>
    </div>
  );
}
