import { cn } from '../utils/format';

interface PaginationProps {
  page: number;
  totalPages: number;
  onPage: (page: number) => void;
}

function pageWindow(page: number, total: number): Array<number | 'gap'> {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  const pages = new Set([1, total, page - 1, page, page + 1]);
  const sorted = [...pages].filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);
  const out: Array<number | 'gap'> = [];
  sorted.forEach((p, i) => {
    if (i > 0 && p - sorted[i - 1] > 1) out.push('gap');
    out.push(p);
  });
  return out;
}

export function Pagination({ page, totalPages, onPage }: PaginationProps) {
  if (totalPages <= 1) return null;
  const btn =
    'inline-flex h-8 min-w-8 items-center justify-center rounded-md px-2.5 text-xs font-medium tabular-nums transition-colors disabled:pointer-events-none disabled:opacity-30';

  return (
    <nav aria-label="Pagination" className="flex items-center justify-between border-t border-hairline pt-5">
      <button
        type="button"
        className={cn(btn, 'text-ink-muted hover:bg-surface-hover hover:text-ink')}
        onClick={() => onPage(page - 1)}
        disabled={page <= 1}
      >
        Previous
      </button>

      <div className="flex items-center gap-1">
        {pageWindow(page, totalPages).map((p, i) =>
          p === 'gap' ? (
            <span key={`gap-${i}`} className="px-1 text-xs text-ink-faint" aria-hidden>
              …
            </span>
          ) : (
            <button
              key={p}
              type="button"
              onClick={() => onPage(p)}
              aria-current={p === page ? 'page' : undefined}
              aria-label={`Page ${p}`}
              className={cn(
                btn,
                p === page ? 'bg-btn-bg text-btn-fg' : 'text-ink-muted hover:bg-surface-hover hover:text-ink',
              )}
            >
              {p}
            </button>
          ),
        )}
      </div>

      <button
        type="button"
        className={cn(btn, 'text-ink-muted hover:bg-surface-hover hover:text-ink')}
        onClick={() => onPage(page + 1)}
        disabled={page >= totalPages}
      >
        Next
      </button>
    </nav>
  );
}
