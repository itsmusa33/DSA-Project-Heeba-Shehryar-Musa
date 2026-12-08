/** Error type thrown by every function in `searchApi.ts` (mock and live). */
export class ApiError extends Error {
  /** HTTP status, if the server answered. */
  readonly status?: number;
  /** true when the API could not be reached at all (network error, CORS, timeout, 502/503/504). */
  readonly offline: boolean;
  /** true when the request aborted due to client timeout (e.g. cold-start wake-up). */
  readonly timedOut: boolean;

  constructor(message: string, opts: { status?: number; offline?: boolean; timedOut?: boolean } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = opts.status;
    this.offline = opts.offline ?? false;
    this.timedOut = opts.timedOut ?? false;
  }
}

/** true for cancellations caused by a newer request superseding a stale one. */
export function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === 'AbortError') ||
    (err instanceof Error && err.name === 'AbortError')
  );
}

export function abortError(): DOMException {
  return new DOMException('Request superseded', 'AbortError');
}

/** setTimeout that rejects with an AbortError if the signal fires first. */
export function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(abortError());
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(abortError());
    }
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}
