import { Fragment, useMemo } from 'react';
import { normalizeWord } from '../utils/format';

const WORD_RE = /([\p{L}\p{N}]+(?:['\u2019][\p{L}\p{N}]+)*)/u;

interface HighlightProps {
  text: string;
  terms: string[];
  className?: string;
}

/**
 * Subtly underlines words whose tokenizer-normalized form matches a query term.
 */
export function Highlight({ text, terms, className }: HighlightProps) {
  const set = useMemo(() => new Set(terms.map((t) => t.toLowerCase())), [terms]);
  const parts = useMemo(() => text.split(WORD_RE), [text]);

  if (set.size === 0) return <span className={className}>{text}</span>;
  return (
    <span className={className}>
      {parts.map((part, i) =>
        i % 2 === 1 && set.has(normalizeWord(part)) ? (
          <mark
            key={i}
            className="bg-transparent font-medium text-ink underline decoration-ink-muted/75 underline-offset-[3px]"
          >
            {part}
          </mark>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </span>
  );
}
