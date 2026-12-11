import { ChevronDown } from 'lucide-react';
import { SORT_OPTIONS } from '../config/constants';
import type { SortKey } from '../types/search';

export function SortSelect({ value, onChange }: { value: SortKey; onChange: (v: SortKey) => void }) {
  return (
    <label className="relative inline-flex items-center gap-1 text-xs text-ink-muted">
      <span>Sort:</span>
      <span className="relative inline-flex items-center">
        <select
          value={value}
          onChange={(e) => onChange(e.target.value as SortKey)}
          aria-label="Sort results"
          className="cursor-pointer appearance-none rounded bg-transparent py-0.5 pl-1 pr-5 text-xs font-medium text-ink transition-colors hover:opacity-80 focus:outline-none"
        >
          {SORT_OPTIONS.map((o) => (
            <option key={o.value} value={o.value} className="bg-surface text-ink">
              {o.label}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute right-0.5 h-3.5 w-3.5 text-ink-muted" aria-hidden />
      </span>
    </label>
  );
}
