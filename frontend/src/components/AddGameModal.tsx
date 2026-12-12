import { Loader2, X } from 'lucide-react';
import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { STEAM_CATEGORIES, STEAM_GENRES } from '../config/constants';
import type { JobSubmission, SubmissionFormat } from '../hooks/useIndexingJobs';
import type { ManualDocumentInput } from '../types/search';
import { cn } from '../utils/format';

const SAMPLE_STEAM_JSON = JSON.stringify(
  {
    '9900042': {
      name: 'Orbital Forge: Space Survival',
      release_date: 'Aug 14, 2025',
      short_description:
        'Survive harsh alien worlds with friends. Mine asteroids, craft oxygen generators and build an orbital station.',
      detailed_description:
        '<p>Crash-land on a frozen moon and fight to survive.</p><p>4-player online co-op with deep crafting.</p>',
      positive: 4210,
      negative: 380,
      recommendations: 3950,
      peak_ccu: 2875,
      developers: ['Orbital Forge'],
      publishers: ['Starlight Interactive'],
      categories: ['Single-player', 'Multi-player', 'Online Co-op'],
      genres: ['Action', 'Indie', 'Simulation'],
    },
  },
  null,
  2,
);

interface AddGameModalProps {
  open: boolean;
  onClose: () => void;
  onSubmit: (submission: JobSubmission) => Promise<unknown>;
}

const TABS: ReadonlyArray<{ id: SubmissionFormat; label: string }> = [
  { id: 'manual', label: 'Manual Entry' },
  { id: 'json', label: 'Upload JSON' },
  { id: 'txt', label: 'Upload TXT' },
];

const INITIAL_MANUAL = {
  app_id: '',
  name: '',
  short_description: '',
  description: '',
  header_image: '',
  release_date: new Date().toISOString().slice(0, 10),
  positive_ratio: '0.92',
  review_count: '1200',
  recommendations: '1050',
  peak_ccu: '450',
  genres: ['Indie', 'Action'] as string[],
  categories: ['Single-player'] as string[],
  developers: '',
  publishers: '',
};

export function AddGameModal({ open, onClose, onSubmit }: AddGameModalProps) {
  const titleId = useId();
  const [tab, setTab] = useState<SubmissionFormat>('manual');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [manual, setManual] = useState(INITIAL_MANUAL);

  const [jsonFile, setJsonFile] = useState<File | null>(null);
  const [jsonPreview, setJsonPreview] = useState<{ count: number; firstName: string } | null>(null);
  const jsonInputRef = useRef<HTMLInputElement>(null);

  const [txtFile, setTxtFile] = useState<File | null>(null);
  const [txtName, setTxtName] = useState('');
  const [txtChars, setTxtChars] = useState<number | null>(null);
  const txtInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const toggleItem = (field: 'genres' | 'categories', value: string) => {
    setManual((m) => ({
      ...m,
      [field]: m[field].includes(value) ? m[field].filter((x) => x !== value) : [...m[field], value],
    }));
  };

  const handleJsonPick = async (file: File | null) => {
    setError(null);
    setJsonFile(file);
    setJsonPreview(null);
    if (!file) return;
    try {
      const text = await file.text();
      const parsed: unknown = JSON.parse(text);
      let count = 0;
      let firstName = file.name;
      if (Array.isArray(parsed)) {
        count = parsed.length;
        const first = parsed[0] as Record<string, unknown> | undefined;
        if (first && typeof first.name === 'string') firstName = first.name;
      } else if (parsed && typeof parsed === 'object') {
        const obj = parsed as Record<string, unknown>;
        if (typeof obj.name === 'string') {
          count = 1;
          firstName = obj.name;
        } else {
          const vals = Object.values(obj).filter((v): v is Record<string, unknown> => Boolean(v && typeof v === 'object'));
          count = vals.length;
          if (vals[0] && typeof vals[0].name === 'string') firstName = vals[0].name;
        }
      }
      if (count === 0) throw new Error('No game records found in JSON file.');
      setJsonPreview({ count, firstName });
    } catch (e) {
      setError(e instanceof SyntaxError ? `Invalid JSON: ${e.message}` : (e as Error).message);
    }
  };

  const handleTxtPick = async (file: File | null) => {
    setError(null);
    setTxtFile(file);
    setTxtChars(null);
    if (!file) return;
    const text = await file.text();
    if (!text.trim()) {
      setError('The selected text file is empty.');
      return;
    }
    setTxtChars(text.length);
  };

  const downloadSampleJson = () => {
    const blob = new Blob([SAMPLE_STEAM_JSON], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'sample_steam_game.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    try {
      setSubmitting(true);
      if (tab === 'manual') {
        if (!manual.name.trim()) throw new Error('Game name is required.');
        if (!manual.short_description.trim() && !manual.description.trim()) {
          throw new Error('Provide a short description or full description.');
        }
        const ratio = Number(manual.positive_ratio);
        const doc: ManualDocumentInput = {
          ...(manual.app_id.trim() ? { app_id: Number(manual.app_id) } : {}),
          name: manual.name.trim(),
          short_description: manual.short_description.trim(),
          description: manual.description.trim() || manual.short_description.trim(),
          ...(manual.header_image.trim() ? { header_image: manual.header_image.trim() } : {}),
          release_date: manual.release_date || new Date().toISOString().slice(0, 10),
          positive_ratio: Number.isFinite(ratio) ? Math.min(Math.max(ratio > 1 ? ratio / 100 : ratio, 0), 1) : 0,
          review_count: Math.max(0, Number(manual.review_count) || 0),
          recommendations: Math.max(0, Number(manual.recommendations) || 0),
          peak_ccu: Math.max(0, Number(manual.peak_ccu) || 0),
          genres: manual.genres,
          categories: manual.categories,
          developers: manual.developers.split(',').map((s) => s.trim()).filter(Boolean),
          publishers: manual.publishers.split(',').map((s) => s.trim()).filter(Boolean),
        };
        await onSubmit({ format: 'manual', doc });
        setManual(INITIAL_MANUAL);
      } else if (tab === 'json') {
        if (!jsonFile) throw new Error('Select a .json file to upload.');
        if (!jsonPreview) throw new Error('Fix the JSON validation error before uploading.');
        await onSubmit({
          format: 'json',
          file: jsonFile,
          label: jsonPreview.count === 1 ? jsonPreview.firstName : `${jsonFile.name} (${jsonPreview.count} games)`,
        });
        setJsonFile(null);
        setJsonPreview(null);
      } else {
        if (!txtFile) throw new Error('Select a .txt file to upload.');
        if (txtChars === null) throw new Error('The selected text file is empty.');
        await onSubmit({
          format: 'txt',
          file: txtFile,
          name: txtName.trim() || undefined,
          label: txtName.trim() || txtFile.name,
        });
        setTxtFile(null);
        setTxtName('');
        setTxtChars(null);
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Submission failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[88vh] w-full max-w-xl flex-col overflow-hidden rounded-md border border-hairline bg-surface text-ink shadow-xl">
        <header className="flex items-center justify-between border-b border-hairline px-5 py-3.5">
          <h2 id={titleId} className="text-sm font-semibold text-ink">
            Add game
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-ink-muted transition-colors hover:text-ink"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </header>

        <div role="tablist" aria-label="Upload format" className="flex border-b border-hairline px-5">
          {TABS.map(({ id, label }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  setTab(id);
                  setError(null);
                }}
                className={cn(
                  '-mb-px border-b-2 px-3 py-2.5 text-xs font-medium transition-colors',
                  active
                    ? 'border-ink text-ink'
                    : 'border-transparent text-ink-muted hover:text-ink',
                )}
              >
                {label}
              </button>
            );
          })}
        </div>

        <form onSubmit={handleSubmit} className="flex flex-1 flex-col overflow-hidden">
          <div className="flex-1 space-y-4 overflow-y-auto p-5 text-sm">
            {error && (
              <div role="alert" className="rounded-md border border-rating-bad/30 bg-canvas px-3 py-2 text-xs text-rating-bad">
                {error}
              </div>
            )}

            {tab === 'manual' && (
              <div className="space-y-3.5">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <Field label="Game name *" className="sm:col-span-2">
                    <input
                      type="text"
                      required
                      placeholder="Space Survival Odyssey"
                      value={manual.name}
                      onChange={(e) => setManual({ ...manual, name: e.target.value })}
                      className="input-field"
                    />
                  </Field>
                  <Field label="App ID">
                    <input
                      type="number"
                      min={1}
                      placeholder="Optional"
                      value={manual.app_id}
                      onChange={(e) => setManual({ ...manual, app_id: e.target.value })}
                      className="input-field tabular-nums"
                    />
                  </Field>
                </div>

                <Field label="Short description *">
                  <textarea
                    rows={2}
                    placeholder="Concise summary of the game…"
                    value={manual.short_description}
                    onChange={(e) => setManual({ ...manual, short_description: e.target.value })}
                    className="input-field resize-none"
                  />
                </Field>

                <Field label="Full description">
                  <textarea
                    rows={3}
                    placeholder="Detailed game description…"
                    value={manual.description}
                    onChange={(e) => setManual({ ...manual, description: e.target.value })}
                    className="input-field resize-y"
                  />
                </Field>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <Field label="Release date" className="col-span-2">
                    <input
                      type="date"
                      value={manual.release_date}
                      onChange={(e) => setManual({ ...manual, release_date: e.target.value })}
                      className="input-field tabular-nums"
                    />
                  </Field>
                  <Field label="Positive (0–1)">
                    <input
                      type="number"
                      step="0.01"
                      min={0}
                      max={1}
                      value={manual.positive_ratio}
                      onChange={(e) => setManual({ ...manual, positive_ratio: e.target.value })}
                      className="input-field tabular-nums"
                    />
                  </Field>
                  <Field label="Reviews">
                    <input
                      type="number"
                      min={0}
                      value={manual.review_count}
                      onChange={(e) => setManual({ ...manual, review_count: e.target.value })}
                      className="input-field tabular-nums"
                    />
                  </Field>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Field label="Developers (comma-separated)">
                    <input
                      type="text"
                      placeholder="Orbital Forge"
                      value={manual.developers}
                      onChange={(e) => setManual({ ...manual, developers: e.target.value })}
                      className="input-field"
                    />
                  </Field>
                  <Field label="Publishers (comma-separated)">
                    <input
                      type="text"
                      placeholder="Starlight Interactive"
                      value={manual.publishers}
                      onChange={(e) => setManual({ ...manual, publishers: e.target.value })}
                      className="input-field"
                    />
                  </Field>
                </div>

                <Field label="Header image URL">
                  <input
                    type="url"
                    placeholder="https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/.../header.jpg"
                    value={manual.header_image}
                    onChange={(e) => setManual({ ...manual, header_image: e.target.value })}
                    className="input-field text-xs"
                  />
                </Field>

                <div>
                  <span className="mb-1.5 block text-xs text-ink-muted">Genres</span>
                  <div className="flex flex-wrap gap-1.5">
                    {STEAM_GENRES.map((g) => {
                      const active = manual.genres.includes(g);
                      return (
                        <button
                          key={g}
                          type="button"
                          onClick={() => toggleItem('genres', g)}
                          aria-pressed={active}
                          className={cn(
                            'rounded-md border px-2 py-1 text-xs transition-colors',
                            active
                              ? 'border-btn-bg bg-btn-bg font-medium text-btn-fg'
                              : 'border-hairline text-ink-muted hover:text-ink',
                          )}
                        >
                          {g}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div>
                  <span className="mb-1.5 block text-xs text-ink-muted">Categories</span>
                  <div className="flex flex-wrap gap-1.5">
                    {STEAM_CATEGORIES.slice(0, 8).map((c) => {
                      const active = manual.categories.includes(c);
                      return (
                        <button
                          key={c}
                          type="button"
                          onClick={() => toggleItem('categories', c)}
                          aria-pressed={active}
                          className={cn(
                            'rounded-md border px-2 py-1 text-xs transition-colors',
                            active
                              ? 'border-btn-bg bg-btn-bg font-medium text-btn-fg'
                              : 'border-hairline text-ink-muted hover:text-ink',
                          )}
                        >
                          {c}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {tab === 'json' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
                  <p>Upload a Steam dataset .json file (keyed by App ID, an array, or a single record).</p>
                  <button type="button" onClick={downloadSampleJson} className="btn-secondary shrink-0">
                    Download sample JSON
                  </button>
                </div>

                <div
                  onClick={() => jsonInputRef.current?.click()}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    const file = e.dataTransfer.files?.[0];
                    if (file) void handleJsonPick(file);
                  }}
                  className="flex cursor-pointer flex-col items-center justify-center rounded-md border border-dashed border-hairline-strong bg-canvas px-6 py-10 text-center transition-colors hover:border-ink-muted"
                >
                  <input
                    ref={jsonInputRef}
                    type="file"
                    accept=".json,application/json"
                    className="sr-only"
                    onChange={(e) => void handleJsonPick(e.target.files?.[0] ?? null)}
                  />
                  <p className="text-sm text-ink">
                    {jsonFile ? jsonFile.name : 'Drop a .json file here, or click to browse'}
                  </p>
                </div>

                {jsonPreview && (
                  <p className="text-xs text-rating-good">
                    Ready to add {jsonPreview.count} game{jsonPreview.count === 1 ? '' : 's'} ({jsonPreview.firstName}).
                  </p>
                )}
              </div>
            )}

            {tab === 'txt' && (
              <div className="space-y-4">
                <p className="text-xs text-ink-muted">
                  Upload a plain-text .txt file. If the title is left blank, the first line is used.
                </p>

                <Field label="Game title (optional)">
                  <input
                    type="text"
                    placeholder="Overrides the first line of the file"
                    value={txtName}
                    onChange={(e) => setTxtName(e.target.value)}
                    className="input-field"
                  />
                </Field>

                <div
                  onClick={() => txtInputRef.current?.click()}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    const file = e.dataTransfer.files?.[0];
                    if (file) void handleTxtPick(file);
                  }}
                  className="flex cursor-pointer flex-col items-center justify-center rounded-md border border-dashed border-hairline-strong bg-canvas px-6 py-10 text-center transition-colors hover:border-ink-muted"
                >
                  <input
                    ref={txtInputRef}
                    type="file"
                    accept=".txt,text/plain"
                    className="sr-only"
                    onChange={(e) => void handleTxtPick(e.target.files?.[0] ?? null)}
                  />
                  <p className="text-sm text-ink">
                    {txtFile ? txtFile.name : 'Drop a .txt file here, or click to browse'}
                  </p>
                </div>

                {txtChars !== null && (
                  <p className="text-xs tabular-nums text-rating-good">
                    Ready to add {txtChars.toLocaleString()} characters.
                  </p>
                )}
              </div>
            )}
          </div>

          <footer className="flex items-center justify-end gap-2 border-t border-hairline px-5 py-3">
            <button type="button" onClick={onClose} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={submitting} className="btn-primary">
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />}
              {submitting ? 'Adding…' : 'Add game'}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}

function Field({ label, className, children }: { label: string; className?: string; children: React.ReactNode }) {
  return (
    <label className={cn('block', className)}>
      <span className="mb-1 block text-xs text-ink-muted">{label}</span>
      {children}
    </label>
  );
}
