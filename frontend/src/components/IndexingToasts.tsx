import { X } from 'lucide-react';
import type { TrackedJob } from '../hooks/useIndexingJobs';

interface IndexingToastsProps {
  jobs: TrackedJob[];
  onDismiss: (jobId: string) => void;
  onSearchGame: (name: string) => void;
}

export function IndexingToasts({ jobs, onDismiss, onSearchGame }: IndexingToastsProps) {
  if (jobs.length === 0) return null;

  return (
    <div
      aria-live="polite"
      aria-label="Indexing notifications"
      className="pointer-events-none fixed bottom-4 right-4 z-40 flex w-full max-w-xs flex-col gap-2"
    >
      {jobs.map((job) => {
        const { status } = job;
        const done = status.status === 'completed';
        const failed = status.status === 'failed';

        return (
          <div
            key={job.jobId}
            role="status"
            className="pointer-events-auto rounded-md border border-hairline bg-surface p-3 text-xs text-ink shadow-md"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <p
                  className={
                    done
                      ? 'font-medium text-rating-good'
                      : failed
                        ? 'font-medium text-rating-bad'
                        : 'font-medium text-ink'
                  }
                >
                  {done ? 'Game added to index' : failed ? 'Could not add game' : 'Adding to index…'}
                </p>
                <p className="mt-0.5 truncate text-ink-muted">{failed ? status.error || job.label : job.label}</p>
                {done && (
                  <button
                    type="button"
                    onClick={() => onSearchGame(job.label)}
                    className="mt-1.5 text-xs font-medium text-ink underline underline-offset-[3px] hover:opacity-80"
                  >
                    Search now
                  </button>
                )}
              </div>
              <button
                type="button"
                onClick={() => onDismiss(job.jobId)}
                className="rounded p-0.5 text-ink-faint hover:text-ink"
                aria-label={`Dismiss notification for ${job.label}`}
              >
                <X className="h-3.5 w-3.5" aria-hidden />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
