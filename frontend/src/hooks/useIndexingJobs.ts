import { useCallback, useEffect, useRef, useState } from 'react';
import { addManualDocument, getJobStatus, uploadDocument } from '../services/searchApi';
import type { IndexingJobStatus, ManualDocumentInput } from '../types/search';

export type SubmissionFormat = 'manual' | 'json' | 'txt';

export type JobSubmission =
  | { format: 'manual'; doc: ManualDocumentInput }
  | { format: 'json'; file: File; label: string }
  | { format: 'txt'; file: File; name?: string; label: string };

export interface TrackedJob {
  jobId: string;
  format: SubmissionFormat;
  /** Human label for the toast (game name or file name). */
  label: string;
  submittedAt: number;
  status: IndexingJobStatus;
  /** Consecutive polling failures (gives up after a few). */
  pollErrors: number;
}

const POLL_MS = 1000;
const MAX_POLL_ERRORS = 5;

const isPending = (j: TrackedJob) => j.status.status === 'queued' || j.status.status === 'indexing';

/**
 * Non-blocking dynamic indexing: submits a document, returns as soon as the
 * API answers 202, then polls `/api/documents/status/{job_id}` in the
 * background while the user keeps searching.
 */
export function useIndexingJobs(onCompleted?: (job: TrackedJob) => void) {
  const [jobs, setJobs] = useState<TrackedJob[]>([]);
  const jobsRef = useRef(jobs);
  jobsRef.current = jobs;
  const inflight = useRef(new Set<string>());
  const onCompletedRef = useRef(onCompleted);
  onCompletedRef.current = onCompleted;

  const submit = useCallback(async (s: JobSubmission): Promise<TrackedJob> => {
    const accepted =
      s.format === 'manual'
        ? await addManualDocument(s.doc)
        : await uploadDocument(s.file, s.format === 'txt' ? s.name : undefined);
    const job: TrackedJob = {
      jobId: accepted.job_id,
      format: s.format,
      label: s.format === 'manual' ? s.doc.name : s.label,
      submittedAt: Date.now(),
      status: { job_id: accepted.job_id, status: accepted.status, app_id: accepted.app_id },
      pollErrors: 0,
    };
    setJobs((prev) => [job, ...prev]);
    return job;
  }, []);

  const dismiss = useCallback((jobId: string) => {
    setJobs((prev) => prev.filter((j) => j.jobId !== jobId));
  }, []);

  const hasPending = jobs.some(isPending);

  useEffect(() => {
    if (!hasPending) return;
    const tick = () => {
      for (const job of jobsRef.current) {
        if (!isPending(job) || inflight.current.has(job.jobId)) continue;
        inflight.current.add(job.jobId);
        getJobStatus(job.jobId)
          .then((status) => {
            setJobs((prev) => prev.map((j) => (j.jobId === job.jobId ? { ...j, status, pollErrors: 0 } : j)));
            if (status.status === 'completed') onCompletedRef.current?.({ ...job, status });
          })
          .catch((err: Error) => {
            setJobs((prev) =>
              prev.map((j) => {
                if (j.jobId !== job.jobId) return j;
                const pollErrors = j.pollErrors + 1;
                return pollErrors >= MAX_POLL_ERRORS
                  ? { ...j, pollErrors, status: { ...j.status, status: 'failed', error: err.message } }
                  : { ...j, pollErrors };
              }),
            );
          })
          .finally(() => inflight.current.delete(job.jobId));
      }
    };
    const t = setInterval(tick, POLL_MS);
    return () => clearInterval(t);
  }, [hasPending]);

  const lastCompleted = jobs.find((j) => j.status.status === 'completed') ?? null;

  return { jobs, submit, dismiss, lastCompleted };
}
