interface EmptyStateProps {
  query: string;
}

export function EmptyState({ query }: EmptyStateProps) {
  return (
    <div className="py-16 text-center">
      <p className="text-sm font-medium text-ink">No results for “{query}”</p>
      <p className="mt-1.5 text-xs text-ink-muted">Try a different title, genre, or keyword.</p>
    </div>
  );
}
