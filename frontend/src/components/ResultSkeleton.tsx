export function ResultSkeleton({ count = 9 }: { count?: number }) {
  return (
    <div
      className="grid grid-cols-1 gap-x-6 gap-y-8 sm:grid-cols-2 lg:grid-cols-3"
      role="status"
      aria-live="polite"
      aria-label="Loading results"
    >
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="animate-pulse">
          <div className="aspect-[460/215] w-full rounded-md bg-neutral-200 dark:bg-neutral-800" />
          <div className="mt-3 h-4 w-3/4 rounded bg-surface-hover" />
          <div className="mt-2 h-3 w-1/2 rounded bg-surface-hover" />
          <div className="mt-2 h-3 w-full rounded bg-surface-hover" />
          <div className="mt-1 h-3 w-4/5 rounded bg-surface-hover" />
        </div>
      ))}
      <span className="sr-only">Searching…</span>
    </div>
  );
}
