export function cn(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ');
}

const compact = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });
const full = new Intl.NumberFormat('en');

export const formatCompact = (n: number): string => compact.format(n);
export const formatNumber = (n: number): string => full.format(n);

/** Formats an ISO date as compact "Apr 2016". */
export function formatDate(iso: string): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return iso || '';
  return new Date(t).toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' });
}

export function formatMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(ms < 10 ? 1 : 0)} ms`;
}

/** Semantic ink color token for positive review percentages (Light + Dark). */
export function ratingColor(ratio: number, reviews: number): string {
  if (reviews === 0) return 'text-ink-muted';
  const pct = ratio * 100;
  if (pct >= 70) return 'text-rating-good';
  if (pct >= 40) return 'text-rating-mid';
  return 'text-rating-bad';
}

/** Trailing word fragment being typed (used as the Trie prefix). Empty if the input ends with a separator. */
export function trailingFragment(input: string): string {
  const m = input.match(/[\p{L}\p{N}']+$/u);
  return m ? m[0] : '';
}

/** Replaces the trailing fragment of `input` with `word`. */
export function replaceTrailingFragment(input: string, word: string): string {
  return input.replace(/[\p{L}\p{N}']*$/u, word);
}

/* ── Lightweight UI display helpers for highlighting & HTML-stripped descriptions ── */

const CHAR_TABLE: Record<string, string> = {
  '\u2019': "'",
  '\u2018': "'",
  '\u201c': '"',
  '\u201d': '"',
  '\u2013': ' ',
  '\u2014': ' ',
  '\u2026': ' ',
};
const CHAR_TABLE_RE = /[\u2018\u2019\u201c\u201d\u2013\u2014\u2026]/g;

const NAMED_ENTITIES: Record<string, string> = {
  amp: '&',
  lt: '<',
  gt: '>',
  quot: '"',
  apos: "'",
  nbsp: ' ',
  rsquo: '\u2019',
  lsquo: '\u2018',
  rdquo: '\u201d',
  ldquo: '\u201c',
  ndash: '\u2013',
  mdash: '\u2014',
  hellip: '\u2026',
  trade: '\u2122',
  reg: '\u00ae',
  copy: '\u00a9',
};

function unescapeHtml(text: string): string {
  return text.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (match, body: string) => {
    if (body[0] === '#') {
      const code = body[1] === 'x' || body[1] === 'X' ? parseInt(body.slice(2), 16) : parseInt(body.slice(1), 10);
      return Number.isFinite(code) ? String.fromCodePoint(code) : match;
    }
    return NAMED_ENTITIES[body.toLowerCase()] ?? match;
  });
}

function normalizeDisplayText(text: string): string {
  let out = text.replace(CHAR_TABLE_RE, (c) => CHAR_TABLE[c] ?? c).toLowerCase();
  // eslint-disable-next-line no-control-regex
  if (!/^[\x00-\x7f]*$/.test(out)) {
    // eslint-disable-next-line no-control-regex
    out = out.normalize('NFD').replace(/[^\x00-\x7f]/g, '');
  }
  return out;
}

/** Normalizes a surface word solely to match backend `matched_terms` in the UI. */
export function normalizeWord(word: string): string {
  let w = normalizeDisplayText(word).replace(/[^a-z0-9']/g, '');
  w = w.replace(/^'+|'+$/g, '');
  if (w.endsWith("'s")) w = w.slice(0, -2);
  return w;
}

/** Normalizes a trailing input fragment to bold the typed prefix in autocomplete suggestions. */
export function normalizePrefix(prefix: string): string {
  return normalizeDisplayText(prefix).replace(/[^a-z0-9']/g, '');
}

/** Strips HTML tags and unescapes entities while preserving paragraph breaks. */
export function cleanDescription(raw: string): string {
  if (!raw) return '';
  let text = raw.replace(/<\/(p|div|li|br|h[1-6])>/gi, '\n');
  text = text.replace(/<br\s*\/?>/gi, '\n');
  text = text.replace(/<[^>]+>/g, ' ');
  if (text.includes('&')) text = unescapeHtml(text);
  return text
    .split(/\r?\n/)
    .map((line) => line.replace(/\s+/g, ' ').trim())
    .filter(Boolean)
    .join('\n\n');
}

const WORD_SCAN_RE = /[\p{L}\p{N}]+(?:['\u2019][\p{L}\p{N}]+)*/gu;

function findFirstMatchIndex(text: string, termSet: Set<string>): number {
  for (const m of text.matchAll(WORD_SCAN_RE)) {
    if (termSet.has(normalizeWord(m[0]))) return m.index ?? 0;
  }
  return -1;
}

/**
 * Returns `short_description` when it contains a matched term (or when no
 * full description is stored). If the query matched only inside `description`,
 * returns a ~220-char excerpt centered around the matched term.
 */
export function pickSnippet(shortDesc: string, fullDesc: string | undefined, matchedTerms: string[]): string {
  const shortClean = cleanDescription(shortDesc).replace(/\n+/g, ' ');
  if (!fullDesc || matchedTerms.length === 0) return shortClean;

  const termSet = new Set(matchedTerms.map((t) => t.toLowerCase()));
  if (shortClean && findFirstMatchIndex(shortClean, termSet) !== -1) {
    return shortClean;
  }

  const bodyClean = cleanDescription(fullDesc).replace(/\n+/g, ' ');
  const hit = findFirstMatchIndex(bodyClean, termSet);
  if (hit === -1) return shortClean || bodyClean;

  const radius = 110;
  let start = Math.max(0, hit - radius);
  let end = Math.min(bodyClean.length, hit + radius);
  if (start > 0) {
    const space = bodyClean.indexOf(' ', start);
    if (space !== -1 && space < hit) start = space + 1;
  }
  if (end < bodyClean.length) {
    const space = bodyClean.lastIndexOf(' ', end);
    if (space > hit) end = space;
  }

  const prefix = start > 0 ? '…' : '';
  const suffix = end < bodyClean.length ? '…' : '';
  return `${prefix}${bodyClean.slice(start, end).trim()}${suffix}`;
}

/**
 * Returns ordered Steam CDN URLs to try for a game's cover art.
 * Prefers Steam's Fastly CDN mirror (`shared.fastly.steamstatic.com`) when the
 * dataset points at Akamai/Cloudflare hosts that may be blocked on some networks,
 * falling back to the original URL if needed.
 */
export function steamImageCandidates(src: string): string[] {
  const trimmed = src.trim();
  if (!trimmed) return [];
  const out: string[] = [];
  const fastly = trimmed
    .replace('://shared.akamai.steamstatic.com/', '://shared.fastly.steamstatic.com/')
    .replace('://cdn.akamai.steamstatic.com/steam/', '://shared.fastly.steamstatic.com/store_item_assets/steam/')
    .replace('://cdn.cloudflare.steamstatic.com/steam/', '://shared.fastly.steamstatic.com/store_item_assets/steam/');
  if (fastly !== trimmed) out.push(fastly);
  out.push(trimmed);
  return out;
}

/**
 * Ordered high-resolution candidates for the Game Detail hero banner:
 * library_hero.jpg (1920x620) -> capsule_616x353.jpg -> stored header_image.
 * Custom (locally added) documents have no Steam assets, so only their own image is used.
 */
export function steamHeroImageCandidates(appId: number, headerImage: string, isCustom?: boolean): string[] {
  const out: string[] = [];
  if (!isCustom && appId > 0) {
    const base = `https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/${appId}`;
    out.push(`${base}/library_hero.jpg`, `${base}/capsule_616x353.jpg`);
  }
  for (const url of steamImageCandidates(headerImage)) {
    if (!out.includes(url)) out.push(url);
  }
  return out;
}
