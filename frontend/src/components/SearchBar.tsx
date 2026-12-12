import { Loader2, Search, X } from 'lucide-react';
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { useAutocomplete } from '../hooks/useAutocomplete';
import { cn, normalizePrefix, replaceTrailingFragment } from '../utils/format';

interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: (query: string) => void;
  compact: boolean;
  loading: boolean;
  autocompleteEnabled: boolean;
}

/**
 * Crisp rectangular search input (WAI-ARIA combobox) with clear button,
 * solid submit button, and plain-text keyboard-navigable autocomplete.
 */
export function SearchBar({ value, onChange, onSubmit, compact, loading, autocompleteEnabled }: SearchBarProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();
  const [focused, setFocused] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const [active, setActive] = useState(-1);

  const { fragment, suggestions } = useAutocomplete(value, autocompleteEnabled && focused);
  const open = autocompleteEnabled && focused && !dismissed && suggestions.length > 0;

  const key = suggestions.join('|');
  useEffect(() => setActive(-1), [key]);

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      const typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
      if (e.key === '/' && !typing && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        inputRef.current?.focus();
        inputRef.current?.select();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const submit = (q: string) => {
    setDismissed(true);
    setActive(-1);
    if (q.trim()) onSubmit(q.trim());
  };

  const choose = (word: string) => {
    const next = replaceTrailingFragment(value, word);
    onChange(next);
    submit(next);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    switch (e.key) {
      case 'ArrowDown':
        if (!open) {
          setDismissed(false);
          return;
        }
        e.preventDefault();
        setActive((i) => (i + 1) % suggestions.length);
        break;
      case 'ArrowUp':
        if (!open) return;
        e.preventDefault();
        setActive((i) => (i <= 0 ? suggestions.length - 1 : i - 1));
        break;
      case 'Enter':
        e.preventDefault();
        if (open && active >= 0) choose(suggestions[active]);
        else submit(value);
        break;
      case 'Escape':
        if (open) {
          e.preventDefault();
          setDismissed(true);
          setActive(-1);
        } else if (value) {
          e.preventDefault();
          onChange('');
        }
        break;
      case 'Tab':
        if (open && active >= 0) {
          e.preventDefault();
          onChange(replaceTrailingFragment(value, suggestions[active]));
          setDismissed(true);
        }
        break;
    }
  };

  const typed = normalizePrefix(fragment);
  const head = value.slice(0, value.length - fragment.length);

  return (
    <form
      role="search"
      className="relative w-full"
      onSubmit={(e) => {
        e.preventDefault();
        submit(value);
      }}
    >
      <div
        className={cn(
          'flex items-center gap-2 rounded-md border border-hairline bg-surface transition-colors focus-within:border-hairline-strong',
          compact ? 'h-9 pl-3 pr-1' : 'h-11 pl-3.5 pr-1.5',
          open && 'rounded-b-none border-hairline-strong',
        )}
      >
        {loading ? (
          <Loader2 className="h-4 w-4 shrink-0 animate-spin text-ink-muted" aria-hidden />
        ) : (
          <Search className="h-4 w-4 shrink-0 text-ink-faint" aria-hidden />
        )}
        <input
          ref={inputRef}
          type="text"
          role="combobox"
          aria-label="Search Steam games"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={listId}
          aria-activedescendant={open && active >= 0 ? `${listId}-opt-${active}` : undefined}
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          placeholder={compact ? 'Search games…' : 'Search by title, genre, or theme…'}
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
            setDismissed(false);
          }}
          onKeyDown={onKeyDown}
          onFocus={() => setFocused(true)}
          onBlur={() => setTimeout(() => setFocused(false), 120)}
          className={cn(
            'min-w-0 flex-1 bg-transparent text-ink placeholder:text-ink-faint focus:outline-none',
            compact ? 'text-sm' : 'text-[15px]',
          )}
        />
        {value && (
          <button
            type="button"
            onClick={() => {
              onChange('');
              inputRef.current?.focus();
            }}
            className="rounded p-1 text-ink-faint transition-colors hover:text-ink"
            aria-label="Clear search"
          >
            <X className="h-3.5 w-3.5" aria-hidden />
          </button>
        )}
        <button
          type="submit"
          className={cn(
            'shrink-0 rounded-md bg-btn-bg font-medium text-btn-fg transition-colors hover:bg-btn-hover',
            compact ? 'h-7 px-3 text-xs' : 'h-8 px-4 text-sm',
          )}
        >
          Search
        </button>
      </div>

      {open && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Search suggestions"
          className="absolute inset-x-0 top-full z-40 overflow-hidden rounded-b-md border border-t-0 border-hairline-strong bg-surface py-1"
        >
          {suggestions.map((s, i) => (
            <li
              key={s}
              id={`${listId}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                choose(s);
              }}
              onMouseEnter={() => setActive(i)}
              className={cn(
                'cursor-pointer truncate px-3.5 py-2 text-sm',
                i === active ? 'bg-surface-hover text-ink' : 'text-ink-muted',
              )}
            >
              <span className="text-ink-faint">{head}</span>
              <span className="text-ink-muted">{s.slice(0, typed.length)}</span>
              <span className="font-medium text-ink">{s.slice(typed.length)}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="sr-only" aria-live="polite">
        {open ? `${suggestions.length} suggestions available` : ''}
      </div>
    </form>
  );
}
