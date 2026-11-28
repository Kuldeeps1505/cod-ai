'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { ArrowUp, ChevronDown, Download, Expand, FolderOpen, MessageSquare, Plus, SlidersHorizontal, Wand2 } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { useWorkspace } from '@/components/layout/AppShell';
import { ActionLink, Button, Callout, Dialog, Empty, Field, IconButton, Loading, Preview, State } from '@/components/ui';
import { useResource } from '@/hooks/useResource';
import {
  ApiIssue, assetUrl, cancelJob, errorMessage, getConversation, getJob, isTerminal, jobResult, listBrandKits, listConversations,
  listProjects, observeJob, retryJob, saveAssetVersion, submitChat, type BrandKit, type Conversation, type DesignBrief, type Job,
} from '@/lib/api';

const ToolMenu = dynamic(() => import('@/components/AgentsPanel'), { loading: () => <Loading label="Loading design tools…" /> });
const AssetTools = dynamic(() => import('@/components/ActionPanel'), { loading: () => <Loading label="Loading image tools…" /> });
const QuickReview = dynamic(() => import('./QuickReview'), { loading: () => <Loading label="Loading review tools…" /> });
type Output = NonNullable<Conversation['messages'][number]['output']>;
const starters = ['Minimalist green poster for a gallery opening', 'Editorial red cover for an independent magazine', 'Warm neutral packaging for a coffee brand'];

function Result({ output, project, another }: { output: Output; project: string; another: () => void }) {
  const [selected, setSelected] = useState(0);
  const [dialog, setDialog] = useState<'preview' | 'tools' | 'refine' | 'review'>();
  const [zoom, setZoom] = useState(false);
  const [notice, setNotice] = useState('');
  const [issue, setIssue] = useState('');
  const [saving, setSaving] = useState(false);
  const id = output.generated_image_urls[selected];
  if (!id) return null;
  async function save() {
    if (saving) return;
    setSaving(true); setIssue(''); setNotice('');
    try { const version = await saveAssetVersion(project, id, 'Generated concept', ''); setNotice(`Saved as version ${version.version_number}.`); }
    catch (cause) { setIssue(errorMessage(cause, 'This design could not be saved.')); }
    finally { setSaving(false); }
  }
  return <section className="studio-results">
    <div className="section-heading"><h2>Design variations</h2>{output.mock && <span className="meta">Development preview</span>}</div>
    <div className="variation-grid">
      {output.generated_image_urls.map((asset, index) => <button type="button" key={asset} aria-pressed={index === selected}
        className="variation-tile" onClick={() => setSelected(index)}>
        <Preview src={assetUrl(asset)} alt={`Variation ${index + 1}`} fit="contain" /><span>Variation {index + 1}</span>
      </button>)}
    </div>
    <div className="inline-actions mt-3">
      <Button onClick={() => { setZoom(false); setDialog('preview'); }}><Expand /> Preview</Button>
      <a href={assetUrl(id, true)} className="control"><Download /> Download</a>
      {project && <Button variant="primary" disabled={saving} onClick={() => void save()}>Save design as version</Button>}
      <ActionLink href={`/editor?${new URLSearchParams({ asset: id, ...(project ? { project } : {}) })}`}>Open in editor</ActionLink>
      <details className="item-menu">
        <summary className="control"><SlidersHorizontal /> More actions</summary>
        <div className="item-popover">
          <button type="button" onClick={another}>Generate another variation</button>
          <button type="button" onClick={() => setDialog('refine')}>Improve design</button>
          <button type="button" onClick={() => setDialog('review')}>Review design</button>
          <button type="button" onClick={() => setDialog('tools')}>Image tools</button>
          {output.generation_prompt && <button type="button" onClick={async () => {
            setNotice(''); setIssue('');
            try { await navigator.clipboard.writeText(output.generation_prompt!); setNotice('Generation prompt copied.'); }
            catch { setIssue('Clipboard access failed. Open Improve design to select and copy the prompt.'); }
          }}>Copy generation prompt</button>}
        </div>
      </details>
    </div>
    {issue && <div className="mt-3"><Callout tone="error">{issue}</Callout></div>}
    {notice && <p role="status" className="meta mt-2">{notice}</p>}
    <Dialog open={!!dialog} onClose={() => setDialog(undefined)} title={
      dialog === 'tools' ? 'Image tools' : dialog === 'refine' ? 'Improve design' :
        dialog === 'review' ? 'Review design' : `Variation ${selected + 1}`
    } wide>
      {dialog === 'tools' ? <div className="legacy-tools"><AssetTools key={id} imagePath={id} /></div> :
        dialog === 'refine' ? <div className="legacy-tools"><ToolMenu initialPrompt={output.generation_prompt} /></div> :
        dialog === 'review' ? <QuickReview key={id} asset={id} /> :
        <div className="stacked"><div className="preview-zoom"><div className={zoom ? 'zoomed' : ''}><Preview src={assetUrl(id)} alt="Generated design preview" fit="contain" priority /></div></div>
          <Button onClick={() => setZoom(!zoom)}>{zoom ? 'Fit preview' : 'Zoom in'}</Button></div>}
    </Dialog>
  </section>;
}

function JobOutput({ id, project, another }: { id: string; project: string; another: () => void }) {
  const [job, setJob] = useState<Job>();
  const [output, setOutput] = useState<Output>();
  const [error, setError] = useState('');
  const [iteration, setIteration] = useState(0);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void getJob(id, controller.signal).then((initial) => observeJob(initial, setJob, controller.signal)).then(async (finished) => {
      if (finished.state === 'COMPLETED') {
        const data = await jobResult<Output>(id, controller.signal);
        if (!controller.signal.aborted) setOutput(data);
      }
    }).catch((reason) => { if (!controller.signal.aborted) setError(errorMessage(reason, 'Could not load generation progress.')); });
    return () => controller.abort();
  }, [id, iteration]);
  async function act(kind: 'cancel' | 'retry') {
    setBusy(true); setError('');
    try { setJob(kind === 'cancel' ? await cancelJob(id) : await retryJob(id)); }
    catch (cause) { setError(errorMessage(cause, 'Could not update the job.')); }
    finally { setBusy(false); setIteration((value) => value + 1); }
  }
  if (output) return <Result output={output} project={project} another={another} />;
  return <div className="studio-job stacked" aria-live="polite">
    {error && <Callout tone="error">{error}</Callout>}
    {job ? <><div className="inline-actions justify-between"><State value={job.state} /><Link className="quiet-link" href={`/jobs?job=${id}`}>Job details</Link></div>
      {!isTerminal(job) && <progress className="w-full" aria-label="Generation progress" value={job.progress?.completed} max={job.progress?.total ?? 1} />}
      {job.error && <p>{job.error.message}</p>}
      <div className="inline-actions">
        {['PENDING', 'QUEUED', 'RETRYING'].includes(job.state) && <Button disabled={busy} onClick={() => void act('cancel')}>Cancel job</Button>}
        {job.state === 'FAILED' && <Button variant="primary" disabled={busy} onClick={() => void act('retry')}>Retry job</Button>}
      </div>
    </> : !error && <Loading label="Loading generation progress…" />}
  </div>;
}

function Session({ id, project, kits, onTurn }: { id: string; project: string; kits: BrandKit[]; onTurn: () => void }) {
  const { account } = useWorkspace();
  const resource = useResource(id, useCallback((signal) => getConversation(id, signal), [id]));
  const [local, setLocal] = useState<Conversation>();
  const [draft, setDraft] = useState('');
  const [aspect, setAspect] = useState('');
  const [platform, setPlatform] = useState('');
  const [kit, setKit] = useState('');
  const [busy, setBusy] = useState(false);
  const [issue, setIssue] = useState('');
  const [tools, setTools] = useState(false);
  const [review, setReview] = useState(false);
  const [briefOpen, setBriefOpen] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const replay = useRef<{ signature: string; key: string } | null>(null);
  const draftKey = `codai_draft_${account.id}_${project}_${id}`;
  const replayKey = `${draftKey}_request`;
  const input = useRef<HTMLTextAreaElement>(null);
  const story = local ?? resource.value;
  const brief = story?.brief;
  useEffect(() => {
    void Promise.resolve().then(() => {
      try {
        setDraft(sessionStorage.getItem(draftKey) ?? '');
        replay.current = JSON.parse(sessionStorage.getItem(replayKey) ?? 'null');
        if (replay.current) {
          const previous = JSON.parse(replay.current.signature);
          setAspect(previous.aspect_ratio ?? '');
          setPlatform(previous.target_platform ?? '');
          setKit(previous.brand_kit_id ?? '');
        }
      } catch { replay.current = null; }
    });
    return () => abort.current?.abort();
  }, [draftKey, replayKey]);
  function updateDraft(value: string) {
    setDraft(value);
    try { sessionStorage.setItem(draftKey, value); } catch { /* The in-memory draft remains available. */ }
  }
  async function send(event?: FormEvent) {
    event?.preventDefault();
    const message = draft.trim();
    if (abort.current || !message || !story) return;
    const controller = new AbortController();
    abort.current = controller;
    setBusy(true); setIssue('');
    const body = {
      session_id: id, project_id: project || undefined, message, brand_kit_id: kit || undefined,
      aspect_ratio: aspect || undefined, target_platform: platform || undefined,
    };
    const signature = JSON.stringify(body);
    if (replay.current?.signature !== signature) replay.current = { signature, key: crypto.randomUUID() };
    try { sessionStorage.setItem(replayKey, JSON.stringify(replay.current)); } catch { /* Keep the key for this tab. */ }
    try {
      const result = await submitChat(body, replay.current.key, controller.signal);
      if (controller.signal.aborted) return;
      const revision = result.revision ?? story.revision + 1;
      if (revision === story.revision + 1) {
        setLocal({ revision, brief: result.brief, messages: [...story.messages, {
          revision, user_message: message, reply: result.reply, job_id: result.job?.id,
          output: result.generated_image_urls?.length ? {
            generated_image_urls: result.generated_image_urls, mock: result.mock, generation_prompt: result.generation_prompt,
          } : undefined,
        }] });
      } else { setLocal(undefined); resource.refresh(); }
      replay.current = null;
      try { sessionStorage.removeItem(replayKey); } catch { /* The current turn is already saved. */ }
      updateDraft(''); onTurn();
      requestAnimationFrame(() => document.getElementById(`turn-${revision}`)?.scrollIntoView({ block: 'nearest' }));
    } catch (cause) {
      if (controller.signal.aborted) return;
      setIssue(errorMessage(cause, 'Could not submit the design request.'));
      if (cause instanceof ApiIssue && cause.code === 'CONVERSATION_CHANGED') { setLocal(undefined); resource.refresh(); }
    }
    finally { abort.current = null; setBusy(false); }
  }
  function dimensions(value?: DesignBrief) {
    return <dl className="brief-properties">
      {([['subject', 'Subject'], ['use_case', 'Use case'], ['style', 'Style'], ['palette', 'Palette'], ['aspect_ratio', 'Aspect ratio'],
        ['target_platform', 'Platform'], ['text_to_include', 'Artwork text'], ['brand_requirements', 'Brand context']] as const)
        .map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{value?.[key] || '—'}</dd></div>)}
    </dl>;
  }
  return <>
    <div className="studio-main">
      <header className="studio-top"><div><h1>Design Studio</h1><p className="meta">Turn a brief into visual concepts.</p></div>
        <div className="inline-actions"><Button variant="ghost" onClick={() => setTools(true)}><SlidersHorizontal /> Design tools</Button>
          <IconButton className="studio-brief-toggle" label="Design brief" onClick={() => setBriefOpen(true)}><ChevronDown /></IconButton></div></header>
      <div className="studio-thread">
        {resource.error && <Callout tone="error">{resource.error} <Button onClick={resource.refresh}>Try again</Button></Callout>}
        {resource.loading && !story ? <Loading label="Loading conversation…" /> : story?.messages.length ? story.messages.map((turn) => {
          const another = () => { updateDraft(turn.user_message); input.current?.focus(); };
          return (
          <article className="studio-turn" id={`turn-${turn.revision}`} key={turn.revision}>
            <div className="studio-prompt"><MessageSquare size={15} /><p>{turn.user_message}</p></div>
            {turn.job_id ? <JobOutput id={turn.job_id} project={project} another={another} /> : turn.output ?
              <Result output={turn.output} project={project} another={another} /> :
              <p className="studio-reply">{turn.reply}</p>}
          </article>
          );
        }) : !resource.error && <div className="studio-start"><Wand2 size={24} aria-hidden="true" />
          <h2>Start a concept</h2><p className="muted">Describe the subject, style, and where your design will be used.</p>
          <div className="studio-starters">{starters.map((starter) => <Button key={starter} variant="ghost" onClick={() => { updateDraft(starter); input.current?.focus(); }}>{starter}</Button>)}</div>
        </div>}
      </div>
      <form className="composer" onSubmit={(event) => void send(event)}>
        <label className="sr-only" htmlFor="studio-prompt">Design prompt</label>
        <textarea id="studio-prompt" ref={input} maxLength={4000} rows={3} value={draft} placeholder="Describe what to design…"
          onChange={(event) => updateDraft(event.target.value)}
          onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send(); } }} />
        {issue && <Callout tone="error">{issue}</Callout>}
        <div className="composer-controls">
          <select className="input" aria-label="Aspect ratio" value={aspect} onChange={(event) => setAspect(event.target.value)}>
            <option value="">Aspect ratio</option>{['1:1', '16:9', '9:16', '4:5', '3:2', '2:3'].map((value) => <option key={value}>{value}</option>)}
          </select>
          <select className="input" aria-label="Target platform" value={platform} onChange={(event) => setPlatform(event.target.value)}>
            <option value="">Platform</option>{['Print', 'Instagram', 'LinkedIn', 'Web', 'Presentation'].map((value) => <option key={value}>{value}</option>)}
          </select>
          {kits.length > 0 && <select className="input" aria-label="Brand kit" value={kit} onChange={(event) => setKit(event.target.value)}>
            <option value="">{project ? 'Project brand kit' : 'Brand kit'}</option>
            {kits.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}
          </select>}
          {busy && <Button variant="ghost" onClick={() => {
            abort.current?.abort();
            setLocal(undefined); resource.refresh(); onTurn();
            setIssue('Stopped waiting. Check the conversation before sending again.');
          }}>Stop waiting</Button>}
          <Button type="submit" variant="primary" disabled={busy || !draft.trim() || !story}><ArrowUp /> {busy ? 'Submitting…' : 'Send'}</Button>
        </div>
        <p className="meta composer-hint">Enter to send · Shift+Enter for a new line</p>
      </form>
    </div>
    <aside className="studio-inspector"><h2>Design brief</h2>{dimensions(brief)}
      {project && <Link className="quiet-link mt-4" href={`/projects/${project}?tab=settings`}>Project brief and brand kit</Link>}
    </aside>
    <Dialog open={tools} onClose={() => { setTools(false); setReview(false); }} title="Design tools" wide>
      <div className="stacked"><div className="inline-actions">
        <Button aria-pressed={!review} onClick={() => setReview(false)}>Generate concepts</Button>
        <Button aria-pressed={review} onClick={() => setReview(true)}>Review an upload</Button>
      </div>
      {review ? <QuickReview /> : <div className="legacy-tools"><ToolMenu /></div>}</div>
    </Dialog>
    <Dialog open={briefOpen} onClose={() => setBriefOpen(false)} title="Design brief">{dimensions(brief)}</Dialog>
  </>;
}

export default function Studio() {
  const params = useSearchParams();
  const router = useRouter();
  const { selected } = useWorkspace();
  const projects = useResource('studio-projects', listProjects);
  const kits = useResource('studio-kits', listBrandKits);
  const sessions = useResource('studio-sessions', listConversations);
  const [open, setOpen] = useState(false);
  const project = params.get('project') ?? '';
  const id = params.get('session') ?? (project || 'studio');
  const projectScope = projects.value?.find((item) => item.id === project)?.workspace_id;
  const availableKits = (kits.value ?? []).filter((kit) => (kit.workspace_id ?? '') === (projectScope ?? ''));
  const chooser = <div className="stacked">
    <Field label="Project context"><select value={project} className="input" onChange={(event) => {
      const value = event.target.value;
      setOpen(false);
      router.push(value ? `/studio?project=${value}` : '/studio');
    }}>
      <option value="">No project</option>
      {projects.value?.filter((item) => (item.workspace_id ?? '') === selected || item.id === project).map((item) =>
        <option key={item.id} value={item.id}>{item.title}</option>)}
    </select></Field>
    <Button onClick={() => {
      const params = new URLSearchParams({ session: crypto.randomUUID() });
      if (project) params.set('project', project);
      setOpen(false); router.push('/studio?' + params.toString());
    }}><Plus /> New concept</Button>
    <h2 className="eyebrow mt-3">Conversations</h2>
    {sessions.value?.filter((entry) => (entry.project_id ?? '') === project).map((entry) => {
      const params = new URLSearchParams({ session: entry.id });
      if (project) params.set('project', project);
      return <Link key={entry.id} href={'/studio?' + params.toString()} title={entry.title ?? 'Untitled concept'}
        aria-current={entry.id === id ? 'page' : undefined} onClick={() => setOpen(false)} className="nav-link studio-recent">
        <MessageSquare size={14} /><span>{entry.title || 'Untitled concept'}</span></Link>;
    })}
    {!sessions.loading && !sessions.value?.length && <p className="meta">Conversations appear here after you send a brief.</p>}
  </div>;
  return <main className="studio">
    <aside className="studio-sidebar">{chooser}</aside>
    <Button className="studio-conversations" variant="ghost" onClick={() => setOpen(true)}><FolderOpen /> Conversations</Button>
    {(/^[0-9A-Za-z_-]{1,64}$/.test(id) && (!project || /^[a-f0-9]{32}$/.test(project))) ?
      <Session key={`${project}:${id}`} id={id} project={project} kits={availableKits} onTurn={sessions.refresh} /> :
      <Empty title="Conversation unavailable" detail="Open a valid conversation or start a new concept." />}
    <Dialog open={open} onClose={() => setOpen(false)} title="Conversations" drawer>{chooser}</Dialog>
  </main>;
}
