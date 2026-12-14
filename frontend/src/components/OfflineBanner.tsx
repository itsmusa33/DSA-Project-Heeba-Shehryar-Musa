import { Loader2 } from 'lucide-react';

interface OfflineBannerProps {
  /** 'waking' displays a calm cold-start notice while the initial request is still in flight. */
  variant?: 'offline' | 'waking';
  message: string;
  onRetry?: () => void;
  retrying?: boolean;
}

export function OfflineBanner({ variant = 'offline', message, onRetry, retrying = false }: OfflineBannerProps) {
  if (variant === 'waking') {
    return (
      <div role="status" aria-live="polite" className="border-b border-hairline bg-surface text-xs text-ink">
        <div className="flex w-full items-center gap-2.5 px-5 py-2.5 sm:px-8">
          <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-ink-muted" aria-hidden />
          <p className="text-ink-muted">
            <span className="font-medium text-ink">Waking up search server…</span> {message}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div role="alert" className="border-b border-hairline bg-surface text-xs text-ink">
      <div className="flex w-full flex-wrap items-center justify-between gap-3 px-5 py-2.5 sm:px-8">
        <p className="text-ink-muted">
          <span className="font-medium text-rating-mid">Search server unavailable.</span> {message}
        </p>
        {onRetry && (
          <button type="button" onClick={onRetry} disabled={retrying} className="btn-secondary py-1">
            {retrying ? 'Retrying…' : 'Retry'}
          </button>
        )}
      </div>
    </div>
  );
}
