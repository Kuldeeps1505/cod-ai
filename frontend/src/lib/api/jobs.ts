import { API_BASE_URL, api, ApiIssue } from './client';

export type JobState = 'PENDING' | 'QUEUED' | 'PROCESSING' | 'RETRYING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';
export interface Job {
  id: string; kind: string; state: JobState; attempt: number; created_at: string;
  updated_at?: string; project_id?: string;
  progress?: { completed: number; total: number; best_score?: number };
  error?: { code: string; message: string; retryable: boolean };
}
export interface PageResult<T> { items: T[]; next_cursor: string | null }
export const isTerminal = (job: Job) => ['COMPLETED', 'FAILED', 'CANCELLED'].includes(job.state);
export const jobsPage = async (after?: string, signal?: AbortSignal, state?: string) =>
  (await api.get<PageResult<Job>>('/jobs', { params: { limit: 24, after, state }, signal })).data;
export const listJobs = async (): Promise<Job[]> => (await jobsPage()).items;
export const getJob = async (id: string, signal?: AbortSignal): Promise<Job> => (await api.get<Job>(`/jobs/${id}`, { signal })).data;
export const jobResult = async <Result>(id: string, signal?: AbortSignal): Promise<Result> => (await api.get<Result>(`/jobs/${id}/result`, { signal })).data;
export const cancelJob = async (id: string) => (await api.post<Job>(`/jobs/${id}/cancel`)).data;
export const retryJob = async (id: string) => (await api.post<{ job: Job }>(`/jobs/${id}/retry`)).data.job;

function wait(ms: number, signal?: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal?.throwIfAborted();
    const abort = () => { clearTimeout(timer); reject(signal?.reason); };
    const timer = setTimeout(() => { signal?.removeEventListener('abort', abort); resolve(); }, ms);
    signal?.addEventListener('abort', abort, { once: true });
  });
}

export async function observeJob(initial: Job, update: (value: Job) => void, signal?: AbortSignal): Promise<Job> {
  let job = initial;
  update(job);
  signal?.throwIfAborted();
  if (typeof EventSource !== 'undefined' && !isTerminal(job)) {
    job = await new Promise<Job>((resolve) => {
      const source = new EventSource(`${API_BASE_URL}/jobs/${job.id}/events`, { withCredentials: true });
      let latest = job;
      const close = () => {
        clearTimeout(timeout);
        source.close();
        signal?.removeEventListener('abort', close);
        resolve(latest);
      };
      const timeout = setTimeout(close, 46000);
      signal?.addEventListener('abort', close, { once: true });
      source.addEventListener('job', (event: MessageEvent<string>) => {
        try {
          latest = JSON.parse(event.data) as Job;
          update(latest);
          if (isTerminal(latest)) close();
        } catch { close(); }
      });
      source.onerror = close;
    });
  }
  const deadline = Date.now() + 12 * 60 * 1000;
  while (!isTerminal(job) && Date.now() < deadline) {
    await wait(2500, signal);
    try {
      job = await getJob(job.id, signal);
      update(job);
    } catch (reason) {
      if (!(reason instanceof ApiIssue) || ![429, 502, 503, 504].includes(reason.status ?? 0)) throw reason;
      await wait(Math.min(60000, (reason.retryAfter ?? 3) * 1000), signal);
    }
  }
  signal?.throwIfAborted();
  return job;
}

export async function postOperation<Result>(url: string, body: object, signal?: AbortSignal): Promise<Result> {
  const response = await api.post<Result & { job?: Job }>(url, body, { signal, headers: { 'Idempotency-Key': crypto.randomUUID() } });
  if (response.status !== 202 || !response.data.job) return response.data;
  const { job, ...metadata } = response.data;
  const result = await observeJob(job, () => window.dispatchEvent(new Event('codai:job-change')), signal);
  if (result.state === 'COMPLETED') return { ...metadata, ...await jobResult<Result>(job.id, signal) } as Result;
  if (result.state === 'CANCELLED') throw new Error('The job was cancelled.');
  if (result.state === 'FAILED') throw new Error(result.error?.message || 'The job failed.');
  throw new Error('The job is still running. See Generation Jobs for its status.');
}
