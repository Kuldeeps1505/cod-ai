'use client';

import { useCallback, useEffect, useState } from 'react';
import { assetUrl, cancelJob, errorMessage, jobResult, listJobs, retryJob, type Job } from '@/lib/api';

interface Output {
  generated_image_url?: string;
  image?: string;
  best_image?: string;
  new_image_path?: string;
  asset_id?: string;
  zip_url?: string;
  zip_path?: string;
  campaign_zip_url?: string;
  design_id?: string;
}

function status(job: Job) {
  return job.state.charAt(0) + job.state.slice(1).toLowerCase();
}

export default function JobHistory() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [expanded, setExpanded] = useState(false);
  const [output, setOutput] = useState<{ url: string; archive: boolean } | null>(null);

  const refresh = useCallback(async () => {
    try {
      setJobs(await listJobs());
    } catch (cause) {
      setError(errorMessage(cause, 'Could not load jobs.'));
    }
  }, []);

  useEffect(() => {
    if (!expanded) return;
    void Promise.resolve().then(refresh);
    const interval = setInterval(() => void refresh(), 5000);
    const update = () => void refresh();
    window.addEventListener('codai:job-change', update);
    return () => {
      clearInterval(interval);
      window.removeEventListener('codai:job-change', update);
    };
  }, [expanded, refresh]);

  async function act(job: Job, action: 'cancel' | 'retry' | 'result') {
    setBusy(job.id);
    setError('');
    try {
      if (action === 'cancel') await cancelJob(job.id);
      if (action === 'retry') await retryJob(job.id);
      if (action === 'result') {
        const result = await jobResult<Output>(job.id);
        const archive = result.zip_url || result.zip_path || result.campaign_zip_url;
        const image = result.generated_image_url || result.image || result.best_image
          || result.new_image_path || result.asset_id || result.design_id;
        const id = archive || image;
        setOutput(id ? { url: assetUrl(id, Boolean(archive)), archive: Boolean(archive) } : null);
        if (!id) setError('Open the project or integration to see the result of this job.');
      }
      await refresh();
    } catch (cause) {
      setError(errorMessage(cause, 'Could not update the job.'));
    } finally {
      setBusy('');
    }
  }

  return (
    <details className="relative" onToggle={(event) => setExpanded(event.currentTarget.open)}>
      <summary className="cursor-pointer rounded-md border border-gray-300 px-3 py-1 text-gray-900">Job history</summary>
      <div className="absolute right-0 z-20 max-h-[70vh] w-[min(25rem,90vw)] overflow-y-auto rounded-xl border border-gray-200 bg-white p-4 shadow-lg">
        {error && <p role="status" className="mb-3 text-red-700">{error}</p>}
        {output && <a className="mb-3 block text-indigo-700 underline" href={output.url}
          target={output.archive ? undefined : '_blank'} rel="noreferrer">{output.archive ? 'Download export' : 'View design'}</a>}
        {jobs.length === 0 && <p className="text-gray-600">No jobs yet.</p>}
        <ul className="divide-y divide-gray-100">
          {jobs.map((job) => (
            <li className="py-2" key={job.id}>
              <div className="flex justify-between gap-2">
                <span className="capitalize text-gray-900">{job.kind.replace(/_/g, ' ')}</span>
                <span className="text-gray-600">{status(job)}</span>
              </div>
              {job.progress && <progress className="w-full" aria-label="Job progress"
                value={job.progress.completed} max={job.progress.total} />}
              {job.error && <p className="my-1 text-gray-700">{job.error.message}</p>}
              {['PENDING', 'QUEUED', 'RETRYING'].includes(job.state) &&
                <button type="button" className="text-indigo-700 underline" disabled={busy === job.id}
                  onClick={() => void act(job, 'cancel')}>Cancel</button>}
              {job.state === 'FAILED' &&
                <button type="button" className="text-indigo-700 underline" disabled={busy === job.id}
                  onClick={() => void act(job, 'retry')}>Retry</button>}
              {job.state === 'COMPLETED' &&
                <button type="button" className="text-indigo-700 underline" disabled={busy === job.id}
                  onClick={() => void act(job, 'result')}>Open result</button>}
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}
