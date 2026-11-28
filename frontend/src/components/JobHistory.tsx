'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Download } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { ActionLink, Button, Callout, Dialog, Empty, Heading, Loading, State } from '@/components/ui';
import { useResource } from '@/hooks/useResource';
import { assetUrl, cancelJob, errorMessage, getJob, isTerminal, jobResult, jobsPage, listProjects, observeJob, retryJob, type Job } from '@/lib/api';
import { dateLabel, jobLabel } from '@/lib/format';

type Output = Record<string, unknown>;
const states = ['PENDING', 'QUEUED', 'PROCESSING', 'RETRYING', 'COMPLETED', 'FAILED', 'CANCELLED'];

function JobDetail({ id, onChange }: { id: string; onChange: () => void }) {
  const [job, setJob] = useState<Job>();
  const [output, setOutput] = useState<Output>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [epoch, setEpoch] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    void getJob(id, abort.signal).then((initial) => observeJob(initial, setJob, abort.signal)).then(async (current) => {
      if (current.state === 'COMPLETED') {
        const result = await jobResult<Output>(id, abort.signal);
        if (!abort.signal.aborted) setOutput(result);
      }
      if (!abort.signal.aborted && isTerminal(current)) onChange();
    }).catch((reason) => { if (!abort.signal.aborted) setError(errorMessage(reason, 'Could not load job details.')); });
    return () => abort.abort();
  }, [id, epoch, onChange]);
  async function act(action: 'cancel' | 'retry') {
    setBusy(true); setError('');
    try { setJob(action === 'cancel' ? await cancelJob(id) : await retryJob(id)); }
    catch (cause) { setError(errorMessage(cause, 'Could not update the job.')); }
    finally { setBusy(false); setEpoch((value) => value + 1); onChange(); }
  }
  const exportId = output?.zip_url ?? output?.zip_path ?? output?.campaign_zip_url;
  const preview = output?.generated_image_url ?? output?.image ?? output?.best_image ?? output?.new_image_path ?? output?.asset_id ?? output?.design_id;
  return <div className="stacked">
    {error && <Callout tone="error">{error}</Callout>}
    {!job && !error && <Loading />}
    {job && <>
      <div className="inline-actions"><strong>{jobLabel[job.kind] ?? job.kind}</strong><State value={job.state} /></div>
      <p className="meta">Created {dateLabel(job.created_at)} · {job.attempt} {job.attempt === 1 ? 'attempt' : 'attempts'}</p>
      {job.progress && <progress aria-label="Job progress" value={job.progress.completed} max={job.progress.total} className="w-full" />}
      {job.error && <Callout tone={job.state === 'FAILED' ? 'error' : 'warning'}>{job.error.message}</Callout>}
      <div className="inline-actions">
        {['PENDING', 'QUEUED', 'RETRYING'].includes(job.state) &&
          <Button disabled={busy} onClick={() => void act('cancel')}>Cancel job</Button>}
        {job.state === 'FAILED' && <Button variant="primary" disabled={busy} onClick={() => void act('retry')}>Retry job</Button>}
        {typeof exportId === 'string' && <a href={assetUrl(exportId, true)} className="control"><Download /> Download export</a>}
        {typeof preview === 'string' && <ActionLink href={`/assets?asset=${preview}`}>View design</ActionLink>}
        {job.project_id && <ActionLink href={`/projects/${job.project_id}`}>Open project</ActionLink>}
      </div>
    </>}
  </div>;
}

export default function JobHistory() {
  const params = useSearchParams();
  const [selected, setSelected] = useState(params.get('job') ?? '');
  const [state, setState] = useState('');
  const [cursors, setCursors] = useState<string[]>(['']);
  const after = cursors.at(-1);
  const data = useResource(`${state}:${after}`, useCallback((signal) => jobsPage(after, signal, state), [after, state]));
  const projects = useResource('job-projects', listProjects);
  const names = new Map(projects.value?.map((project) => [project.id, project.title]));
  useEffect(() => { const timer = setInterval(data.refresh, 12000); return () => clearInterval(timer); }, [data.refresh]);
  const valid = /^[a-f0-9]{32}$/.test(selected);
  const items = data.value?.items ?? [];
  return <main className="sheet"><Heading title="Generation jobs" description="Check progress, open finished work, and retry failed jobs.">
    <ActionLink variant="primary" href="/studio">Open Studio</ActionLink>
  </Heading>
    <div className="toolbar-row">
      <select className="input" aria-label="Filter job status" value={state} onChange={(event) => { setState(event.target.value); setCursors(['']); }}>
        <option value="">All states</option>{states.map((value) => <option key={value} value={value}>{value[0] + value.slice(1).toLowerCase()}</option>)}
      </select><Button onClick={data.refresh}>Refresh</Button>
    </div>
    {data.error ? <Callout tone="error">{data.error}</Callout> : data.loading && !data.value ? <Loading /> : items.length ? <ul className="surface-list">
      {items.map((job) => <li className="overview-line job-line" key={job.id}>
        <div><button type="button" className="project-title text-left" onClick={() => setSelected(job.id)}>{jobLabel[job.kind] ?? job.kind}</button>
          {job.project_id && names.has(job.project_id) && <p className="meta">{names.get(job.project_id)}</p>}</div>
        <div className="inline-actions"><State value={job.state} />{job.progress && <progress aria-label="Progress" value={job.progress.completed} max={job.progress.total} />}</div>
        <span className="meta">{dateLabel(job.created_at)}</span>
        <Button variant="ghost" onClick={() => setSelected(job.id)}>Details</Button>
      </li>)}
    </ul> : <Empty title="No jobs to display" detail="When you start work in Studio, its progress and output will appear here." />}
    {(cursors.length > 1 || data.value?.next_cursor) && <div className="pagination">
      <Button disabled={cursors.length <= 1} onClick={() => setCursors((value) => value.slice(0, -1))}>Previous</Button>
      <Button disabled={!data.value?.next_cursor} onClick={() => setCursors((value) => [...value, data.value!.next_cursor!])}>Next</Button>
    </div>}
    <Dialog open={valid} onClose={() => setSelected('')} title="Job details">{valid && <JobDetail key={selected} id={selected} onChange={data.refresh} />}</Dialog>
    {params.get('from') === 'studio' && <Link className="text-link" href="/studio">Return to Studio</Link>}
  </main>;
}
