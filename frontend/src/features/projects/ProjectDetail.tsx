'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { ArrowLeft, ArrowUpRight, Download, PencilRuler, Upload, Wand2 } from 'lucide-react';
import { useCallback, useState, type FormEvent } from 'react';
import { ActionLink, Button, Callout, Dialog, Empty, Field, Heading, Loading, Preview } from '@/components/ui';
import { ReviewSummary } from './ReviewSummary';
import VersionCollaboration from '@/components/VersionCollaboration';
import { useResource } from '@/hooks/useResource';
import {
  assetUrl, createReviewLink, decideRevisionItem, errorMessage, getDesignProject, listBrandKits, listRevisionItems, regenerateVersion,
  restoreVersion, reviewProjectVersion, revokeReviewLink, saveAssetVersion, syncRevisionItems, updateDesignProject,
  uploadProjectVersion, versionImageUrl, type DesignCategory, type DesignProject,
  type ProjectVersion, type RevisionItem,
} from '@/lib/api';
import { categoryLabel, dateLabel } from '@/lib/format';

const tabs = ['Overview', 'Designs', 'Versions', 'Reviews', 'Activity', 'Settings'];

function ProjectSettings({ project, onSaved }: { project: DesignProject; onSaved: () => void }) {
  const kits = useResource('project-kits', listBrandKits);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(''); setStatus('');
    const form = new FormData(event.currentTarget);
    const text = (key: string) => String(form.get(key) ?? '').trim();
    const lines = (key: string) => text(key).split('\n').map((item) => item.trim()).filter(Boolean);
    try {
      await updateDesignProject({ id: project.id, title: text('title'), category: text('category') as DesignCategory,
        brand_kit_id: text('brand') || null, brief: { intended_use: text('use'), audience: text('audience'),
          style_direction: text('style'), requirements: lines('requirements'), constraints: lines('constraints'),
          assumptions: lines('assumptions'), unknowns: lines('unknowns') } });
      setStatus('Project updated.'); onSaved();
    } catch (cause) { setError(errorMessage(cause, 'Could not save project details.')); }
    finally { setBusy(false); }
  }
  return <form className="form-stack project-form" onSubmit={save}>
    <Field label="Project title"><input className="input" required name="title" maxLength={120} defaultValue={project.title} /></Field>
    <Field label="Category"><select className="input" name="category" defaultValue={project.category}>
      {Object.entries(categoryLabel).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
    </select></Field>
    <Field label="Brand kit"><select className="input" name="brand" defaultValue={project.brand_kit_id ?? ''}>
      <option value="">No brand kit</option>
      {project.brand_kit_id && !kits.value?.some((kit) => kit.id === project.brand_kit_id) && <option value={project.brand_kit_id}>Current kit</option>}
      {kits.value?.filter((kit) => (kit.workspace_id ?? '') === (project.workspace_id ?? '')).map((kit) => <option key={kit.id} value={kit.id}>{kit.name}</option>)}
    </select></Field>
    {([['use', 'Project description', project.brief.intended_use], ['audience', 'Audience', project.brief.audience],
      ['style', 'Style direction', project.brief.style_direction]] as const).map(([key, label, value]) =>
      <Field key={key} label={label}><input className="input" name={key} maxLength={500} defaultValue={value} /></Field>)}
    {(['requirements', 'constraints', 'assumptions', 'unknowns'] as const).map((key) =>
      <Field key={key} label={`${key.charAt(0).toUpperCase() + key.slice(1)} (one per line)`}>
        <textarea name={key} rows={2} className="input" defaultValue={project.brief[key].join('\n')} />
      </Field>)}
    {error && <Callout tone="error">{error}</Callout>}{status && <p role="status">{status}</p>}
    <Button type="submit" variant="primary" disabled={busy}>Save project brief</Button>
  </form>;
}

function Comparison({ project, current, right }: { project: string; current: ProjectVersion; right: ProjectVersion }) {
  const [overlay, setOverlay] = useState(false);
  const [split, setSplit] = useState(50);
  const photo = (version: ProjectVersion) => <Preview src={versionImageUrl(project, version.id)} alt={`Version ${version.version_number}`} fit="contain" />;
  return <div className="stacked">
    <div className="inline-actions">
      <Button aria-pressed={!overlay} onClick={() => setOverlay(false)}>Side by side</Button>
      <Button aria-pressed={overlay} onClick={() => setOverlay(true)}>Before and after</Button>
    </div>
    {overlay ? <>
      <div className="comparison-overlay">{photo(current)}<div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}>{photo(right)}</div></div>
      <Field label="Before and after split"><input type="range" min={0} max={100} value={split} onChange={(event) => setSplit(Number(event.target.value))} /></Field>
    </> : <div className="compare-grid">{[right, current].map((version) => <div key={version.id}>
      {photo(version)}<p className="mt-2 font-semibold">v{version.version_number} · {version.label}{version.id === current.id ? ' · Current' : ''}</p>
      <p className="meta">{dateLabel(version.created_at)}{version.change_notes && ` · ${version.change_notes}`}</p>
      {version.review && <p className="muted mt-2">{version.review.summary}</p>}
      {version.feedback.length > 0 && <details className="mt-2"><summary className="quiet-link">Reviewer feedback ({version.feedback.length})</summary>
        <ul className="plain-list">{version.feedback.map((feedback) => <li key={feedback.id}>
          <p>{feedback.comment || feedback.reviewer_name || 'Guest reviewer'}</p><p className="meta">
            Clarity {feedback.clarity}/5 · Usability {feedback.usability}/5 · Fit {feedback.requirement_fit}/5 · Visual appeal {feedback.visual_appeal}/5
          </p>
        </li>)}</ul>
      </details>}
    </div>)}</div>}
  </div>;
}

export default function ProjectDetail({ id }: { id: string }) {
  const params = useSearchParams();
  const tab = tabs.find((tab) => tab.toLowerCase() === params.get('tab')) ?? 'Overview';
  function setTab(next: string) {
    const url = new URL(window.location.href);
    if (next === 'Overview') url.searchParams.delete('tab');
    else url.searchParams.set('tab', next.toLowerCase());
    window.history.replaceState(null, '', url);
  }
  const resource = useResource(id, useCallback((signal) => getDesignProject(id, signal), [id]));
  const project = resource.value;
  const [versionId, setVersion] = useState('');
  const [compare, setCompare] = useState('');
  const [dialog, setDialog] = useState<'upload' | 'restore'>();
  const revisionData = useResource(id, useCallback((signal) => listRevisionItems(id, signal), [id]));
  const [revisionItems, setRevisionItems] = useState<RevisionItem[]>();
  const [candidate, setCandidate] = useState<{ version: string; asset: string }>();
  const [share, setShare] = useState<{ version: string; url: string }>();
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const current = project?.versions.find((item) => item.version_number === project.current_version);
  const version = project?.versions.find((item) => item.id === versionId) ?? current;
  const previous = project?.versions.find((item) => item.id === compare && item.id !== current?.id) ??
    project?.versions.find((item) => item.id !== current?.id);
  const instructions = (revisionItems ?? revisionData.value ?? []).filter((item) => item.version_id === version?.id);
  const approved = instructions.filter((item) => item.decision === 'accepted');

  async function action(task: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError(''); setNotice('');
    try { await task(); resource.refresh(); }
    catch (cause) { setError(errorMessage(cause, 'The project could not be updated.')); }
    finally { setBusy(false); }
  }
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const image = form.get('image');
    if (!(image instanceof File) || image.size > 10 * 1024 * 1024) { setError('Choose a PNG, JPEG, or WebP image up to 10 MB.'); return; }
    await action(async () => {
      const result = await uploadProjectVersion(id, image, String(form.get('label') || ''), String(form.get('notes') || ''));
      setVersion(result.id); setDialog(undefined); setTab('Versions');
      setNotice('Version uploaded.');
    });
  }

  if (resource.error && !project) return <main className="sheet"><Heading title="Project unavailable" /><Callout tone="error">{resource.error}</Callout>
    <div className="inline-actions mt-4"><Button onClick={resource.refresh}>Try again</Button><ActionLink href="/projects">Back to projects</ActionLink></div></main>;
  if (!project) return <main className="sheet"><Loading label="Loading project…" /></main>;
  return <main className="sheet">
    <Link href="/projects" className="quiet-link mb-4"><ArrowLeft size={14} /> Projects</Link>
    <Heading title={project.title} description={`${categoryLabel[project.category]} · Updated ${dateLabel(project.updated_at)}`}>
      <ActionLink href={`/studio?project=${id}`}><Wand2 /> Open in Studio</ActionLink>
      {!project.workspace_id && <ActionLink href={`/editor?project=${id}`}><PencilRuler /> Edit design</ActionLink>}
      <Button variant="primary" onClick={() => { setDialog('upload'); setError(''); }}><Upload /> Upload version</Button>
    </Heading>
    <nav className="tabs" aria-label="Project sections">{tabs.map((name) => <button type="button" key={name}
      aria-current={name === tab ? 'page' : undefined} onClick={() => { setTab(name); setError(''); }}>{name}</button>)}</nav>
    {error && !dialog && <div className="mb-4"><Callout tone="error">{error}</Callout></div>}
    {notice && <p className="meta mb-3" role="status">{notice}</p>}
    {(tab === 'Overview' || tab === 'Designs') && <div className="project-detail-grid">
      {current ? <Preview src={versionImageUrl(id, current.id)} alt={`${project.title} current design`} fit="contain" priority /> :
        <Empty title="No design version yet" detail="Upload a design or save a generated variation to this project." />}
      <section className="stacked">
        <div><p className="eyebrow">Project brief</p><h2 className="mt-2 font-semibold">{current ? `Current · v${current.version_number}` : 'First draft'}</h2>
          <p className="muted mt-2">{project.brief.intended_use || 'Add a description and requirements in project settings.'}</p></div>
        {project.brief.requirements.length > 0 && <ul className="plain-list">{project.brief.requirements.map((item, index) => <li key={index}>{item}</li>)}</ul>}
        <Button onClick={() => setTab('Settings')}>Edit brief</Button>
        {current && <a className="control" href={versionImageUrl(id, current.id)} download><Download /> Export current version</a>}
      </section>
    </div>}
    {(tab === 'Versions' || tab === 'Reviews' || tab === 'Activity') && project.versions.length > 0 && <div className="stacked">
      <div className="toolbar-row pt-0">
        <Field label="Design version"><select className="input" value={version?.id ?? ''} onChange={(event) => { setVersion(event.target.value); setError(''); }}>
          {project.versions.map((item) => <option value={item.id} key={item.id}>v{item.version_number} · {item.label}{item.id === current?.id ? ' · Current' : ''}</option>)}
        </select></Field>
        {version && <><a className="control mt-5" href={versionImageUrl(id, version.id)} download><Download /> Export version</a>
          {version.id !== current?.id && <Button className="mt-5" onClick={() => setDialog('restore')}>Restore v{version.version_number}</Button>}</>}
      </div>
      {tab === 'Versions' && <>
        {previous && current ? <>
          <Field label="Compare with current"><select className="input max-w-[250px]" value={previous.id} onChange={(event) => setCompare(event.target.value)}>
            {project.versions.filter((item) => item.id !== current.id).map((item) => <option key={item.id} value={item.id}>v{item.version_number} · {item.label}</option>)}
          </select></Field><Comparison project={id} current={current} right={previous} />
        </> : version && <Preview src={versionImageUrl(id, version.id)} alt={version.label} fit="contain" />}
      </>}
      {tab !== 'Versions' && version && <div className="project-detail-grid">
        <div className="stacked">
          <VersionCollaboration key={version.id} project={id} version={version.id} image={versionImageUrl(id, version.id)} />
        </div>
        <section className="stacked">
          <div className="inline-actions">
            <Button disabled={busy} onClick={() => void action(async () => { await reviewProjectVersion(id, version.id); setNotice('Review saved.'); })}>Review design</Button>
            <Button disabled={busy} onClick={() => void action(async () => {
              const link = await createReviewLink(id, version.id);
              setShare({ version: version.id, url: new URL(link.url_path, window.location.origin).toString() });
            })}>{version.active_review_link ? 'Replace review link' : 'Create private review link'}</Button>
            {version.active_review_link && <Button variant="danger" disabled={busy} onClick={() => void action(async () => {
              await revokeReviewLink(id, version.active_review_link!.id); setShare(undefined); setNotice('Review link revoked.');
            })}>Revoke link</Button>}
          </div>
          {share?.version === version.id && <div className="stacked"><Field label="Private review URL"><input className="input" readOnly value={share.url} onFocus={(event) => event.target.select()} /></Field>
            <div className="inline-actions">
              <Button onClick={async () => {
                try { await navigator.clipboard.writeText(share.url); setNotice('Review link copied.'); }
                catch { setError('Select the review URL and copy it from the field.'); }
              }}>Copy link</Button>
              <a className="quiet-link" href={share.url} target="_blank" rel="noreferrer">Open guest review <ArrowUpRight size={14} /></a>
            </div></div>}
          {version.review && <ReviewSummary review={version.review} />}
          {version.feedback.length > 0 && <div className="stacked"><h3 className="font-semibold">Reviewer feedback</h3><ul className="surface-list">
            {version.feedback.map((item) => <li className="py-2" key={item.id}><strong>{item.reviewer_name || 'Guest reviewer'}</strong><p>{item.comment}</p><p className="meta">{dateLabel(item.created_at)} · Clarity {item.clarity}/5 · Fit {item.requirement_fit}/5</p></li>)}
          </ul></div>}
          <div className="stacked"><h3 className="font-semibold">Revision instructions</h3>
            {revisionData.error && <Callout tone="error">{revisionData.error}</Callout>}
            <Button disabled={busy} onClick={() => void action(async () => setRevisionItems(await syncRevisionItems(id)))}>Build / refresh change list</Button>
            {instructions.map((item) => <form className="revision-form" key={item.id} onSubmit={(event) => {
              event.preventDefault();
              const instruction = String(new FormData(event.currentTarget).get('instruction'));
              const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement;
              void action(async () => {
                const after = await decideRevisionItem(id, item.id, submitter.value === 'dismissed' ? 'dismissed' : 'accepted', instruction);
                setRevisionItems((values) => (values ?? revisionData.value ?? []).map((value) => value.id === after.id ? after : value));
              });
            }}>
              <Field label="Revision instruction"><textarea className="input" name="instruction" rows={3} maxLength={2000}
                defaultValue={item.final_instruction || item.instruction} required /></Field>
              <p className="meta">{item.decision} · {item.reason}</p>
              <div className="inline-actions"><Button type="submit" value="accepted" disabled={busy}>Accept instruction</Button>
                <Button type="submit" value="dismissed" variant="ghost" disabled={busy}>Dismiss</Button></div>
            </form>)}
            {approved.length > 0 && <Button variant="primary" disabled={busy} onClick={() => void action(async () => {
              const result = await regenerateVersion(id, version.id); setCandidate({ version: version.id, asset: result.asset_id });
            })}>Generate approved revision</Button>}
            {candidate?.version === version.id && <>
              <a className="quiet-link" href={assetUrl(candidate.asset)} target="_blank" rel="noreferrer">Preview generated revision <ArrowUpRight size={14} /></a>
              <Button disabled={busy} onClick={() => void action(async () => {
                await saveAssetVersion(id, candidate.asset, 'Approved revision', approved.map((item) => item.final_instruction).join('\n').slice(0, 2000));
                setCandidate(undefined); setVersion(''); setTab('Versions');
              })}>Save as a new version</Button>
            </>}
          </div>
        </section>
      </div>}
    </div>}
    {(tab === 'Versions' || tab === 'Reviews' || tab === 'Activity') && project.versions.length === 0 &&
      <Empty title="Upload or generate a version first" detail="Version history and review tools become available when a design is saved." />}
    {tab === 'Settings' && <ProjectSettings key={project.id} project={project} onSaved={resource.refresh} />}
    <Dialog open={!!dialog} title={dialog === 'restore' ? 'Restore this version?' : 'Upload project version'}
      onClose={() => { if (!busy) setDialog(undefined); }}>
      {dialog === 'upload' ? <form className="form-stack" onSubmit={upload}>
        <Field label="Design file"><input className="input" name="image" type="file" accept="image/png,image/jpeg,image/webp" required /></Field>
        <Field label="Version label"><input className="input" name="label" maxLength={120} /></Field>
        <Field label="Change notes"><textarea className="input" name="notes" rows={3} maxLength={2000} /></Field>
        {error && <Callout tone="error">{error}</Callout>}<Button type="submit" variant="primary" disabled={busy}>Upload version</Button>
      </form> : version && <div className="form-stack"><p>Make version {version.version_number} current? Later versions stay in the history.</p>
        {error && <Callout tone="error">{error}</Callout>}<Button variant="primary" disabled={busy} onClick={() => void action(async () => {
          await restoreVersion(id, version.id); setDialog(undefined); setNotice(`Version ${version.version_number} restored.`);
        })}>Restore version</Button></div>}
    </Dialog>
  </main>;
}
