'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { ArrowUpRight, Ellipsis, FolderPlus, LayoutGrid, List, PencilRuler, Plus, Search, Wand2 } from 'lucide-react';
import { useRef, useState, type FormEvent } from 'react';
import { useWorkspace } from '@/components/layout/AppShell';
import { ActionLink, Button, Callout, Dialog, Empty, Field, Heading, IconButton, Loading, Preview } from '@/components/ui';
import { useResource } from '@/hooks/useResource';
import {
  claimProject, createDesignProject, deleteDesignProject, errorMessage, getDesignProject, listProjects,
  updateDesignProject, versionImageUrl, type DesignCategory, type ProjectAccess,
} from '@/lib/api';
import { categoryLabel, dateLabel } from '@/lib/format';

export function ProjectTile({ project, actions }: { project: ProjectAccess; actions?: React.ReactNode }) {
  return <article className="project-card">
    <Link href={`/projects/${project.id}`} aria-label={`Open ${project.title}`} className="project-cover">
      <Preview src={project.preview_version_id ? versionImageUrl(project.id, project.preview_version_id) : undefined} alt={`${project.title} design preview`} />
    </Link>
    <div className="project-card-info">
      <div className="project-copy"><Link className="project-title" href={`/projects/${project.id}`}>{project.title}</Link>
        <p className="meta">{categoryLabel[project.category ?? 'general']}{project.current_version ? ` · v${project.current_version}` : ''}</p>
      </div>
      {actions ?? <Link title="Open project" aria-label={`Open project details for ${project.title}`} href={`/projects/${project.id}`} className="control control--icon" data-variant="ghost"><ArrowUpRight /></Link>}
    </div>
    {project.updated_at && <div className="project-date meta">Updated {dateLabel(project.updated_at)}</div>}
  </article>;
}

export default function ProjectList() {
  const workspace = useWorkspace();
  const resources = useResource('projects', listProjects);
  const router = useRouter();
  const params = useSearchParams();
  const [filter, setFilter] = useState('');
  const [sort, setSort] = useState('recent');
  const [category, setCategory] = useState('');
  const [layout, setLayout] = useState('grid');
  const [page, setPage] = useState(0);
  const [creating, setCreating] = useState(params.get('create') === '1');
  const [action, setAction] = useState<{ kind: 'rename' | 'delete'; project: ProjectAccess }>();
  const [claim, setClaim] = useState(false);
  const [legacy, setLegacy] = useState<{ id: string; title: string; access_token: string }[]>([]);
  const [legacyId, setLegacyId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const pending = useRef(false);
  const scoped = (resources.value ?? []).filter((project) => (project.workspace_id ?? '') === workspace.selected);
  const projects = scoped.filter((project) =>
    project.title.toLowerCase().includes(filter.toLowerCase()) && (!category || category === project.category)
  ).sort((a, b) => sort === 'name' ? a.title.localeCompare(b.title) : (b.updated_at ?? '').localeCompare(a.updated_at ?? ''));
  const pageSize = 12;
  const current = Math.min(page, Math.max(0, Math.ceil(projects.length / pageSize) - 1));
  const visible = projects.slice(current * pageSize, (current + 1) * pageSize);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    pending.current = true;
    setBusy(true); setError('');
    const form = new FormData(event.currentTarget);
    try {
      if (claim) {
        const saved = legacy.find((item) => item.id === legacyId);
        const id = saved?.id ?? String(form.get('id'));
        await claimProject(id, saved?.access_token ?? String(form.get('token')));
        try {
          localStorage.setItem('codai-project-access-v1', JSON.stringify(legacy.filter((item) => item.id !== id)));
        } catch { /* The successful server claim is authoritative. */ }
        setClaim(false);
        router.push(`/projects/${id}`);
      } else if (action?.kind === 'delete') {
        await deleteDesignProject(action.project.id);
        setAction(undefined);
      } else if (action?.kind === 'rename') {
        const project = await getDesignProject(action.project.id);
        await updateDesignProject({ ...project, title: String(form.get('title')).trim() });
        setAction(undefined);
      } else {
        const project = await createDesignProject(String(form.get('title')).trim(), String(form.get('category')) as DesignCategory, workspace.selected || undefined);
        setCreating(false);
        router.push(`/projects/${project.id}`);
      }
      resources.refresh();
    } catch (cause) { setError(errorMessage(cause, 'The project could not be updated.')); }
    finally { setBusy(false); pending.current = false; }
  }

  const menu = (project: ProjectAccess) => <details className="item-menu">
    <summary className="control control--icon" aria-label={`Actions for ${project.title}`}><Ellipsis size={16} /></summary>
    <div className="item-popover">
      <Link href={`/studio?project=${project.id}`}><Wand2 size={15} /> Open in Studio</Link>
      {!project.workspace_id && <Link href={`/editor?project=${project.id}`}><PencilRuler size={15} /> Edit design</Link>}
      <button type="button" onClick={() => { setError(''); setAction({ kind: 'rename', project }); }}>Rename</button>
      <button type="button" className="danger-text" onClick={() => { setError(''); setAction({ kind: 'delete', project }); }}>Delete project</button>
    </div>
  </details>;

  return <main className="sheet">
    <Heading title="Projects" description="Keep designs, versions, and review feedback together.">
      <Button variant="ghost" onClick={() => {
        setLegacyId('');
        try {
          const stored: unknown = JSON.parse(localStorage.getItem('codai-project-access-v1') ?? '[]');
          setLegacy(Array.isArray(stored) ? stored.filter((item) => item && typeof item.id === 'string' &&
            typeof item.title === 'string' && typeof item.access_token === 'string') : []);
        } catch { setLegacy([]); }
        setClaim(true); setError('');
      }}>Claim legacy project</Button>
      <Button variant="primary" onClick={() => { setCreating(true); setError(''); }}><Plus /> New project</Button>
    </Heading>
    <div className="toolbar-row">
      <div className="search-field search-box"><Search size={16} /><input className="input" aria-label="Search projects" placeholder="Search projects"
        value={filter} onChange={(event) => { setFilter(event.target.value); setPage(0); }} /></div>
      <select className="input" aria-label="Filter category" value={category} onChange={(event) => { setCategory(event.target.value); setPage(0); }}>
        <option value="">All categories</option>{Object.entries(categoryLabel).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select>
      <select className="input" aria-label="Sort projects" value={sort} onChange={(event) => { setSort(event.target.value); setPage(0); }}>
        <option value="recent">Recently updated</option><option value="name">Name</option>
      </select>
      <IconButton label="Grid view" aria-pressed={layout === 'grid'} onClick={() => setLayout('grid')}><LayoutGrid /></IconButton>
      <IconButton label="List view" aria-pressed={layout === 'list'} onClick={() => setLayout('list')}><List /></IconButton>
    </div>
    {resources.error && <Callout tone="error">{resources.error} <Button onClick={resources.refresh}>Try again</Button></Callout>}
    {resources.loading && !resources.value ? <Loading label="Loading your projects…" /> : visible.length ? (
      <div className={layout === 'grid' ? 'project-grid' : 'project-list'}>{visible.map((project) =>
        <ProjectTile key={project.id} project={project} actions={menu(project)} />)}</div>
    ) : !resources.error && <Empty title={scoped.length ? 'No matching projects' : 'Create your first project'}
      detail={scoped.length ? 'Change your search or filter to see more projects.' : 'A project keeps design versions and review decisions in one place.'}>
      {!scoped.length && <Button onClick={() => setCreating(true)}><FolderPlus /> Create project</Button>}
    </Empty>}
    {projects.length > pageSize && <div className="pagination">
      <span className="meta">{current * pageSize + 1}–{Math.min(projects.length, (current + 1) * pageSize)} of {projects.length}</span>
      <Button disabled={!current} onClick={() => setPage(current - 1)}>Previous</Button>
      <Button disabled={(current + 1) * pageSize >= projects.length} onClick={() => setPage(current + 1)}>Next</Button>
    </div>}
    <Dialog open={Boolean(creating || action || claim)} onClose={() => { if (!busy) { setCreating(false); setAction(undefined); setClaim(false); } }}
      title={claim ? 'Claim legacy project' : action?.kind === 'delete' ? 'Delete project?' : action ? 'Rename project' : 'Create project'}>
      <form className="form-stack" onSubmit={submit}>
        {claim ? <>
          {legacy.length > 0 && <Field label="Projects saved in this browser"><select className="input" value={legacyId}
            onChange={(event) => setLegacyId(event.target.value)}>
            <option value="">Enter project details manually</option>
            {legacy.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select></Field>}
          {!legacyId && <>
            <Field label="Project ID"><input className="input" name="id" required pattern="[0-9a-f]{32}" /></Field>
            <Field label="Original project token"><input className="input" name="token" required type="password" minLength={16} maxLength={128} /></Field>
          </>}
        </> : action?.kind === 'delete' ?
          <p>Delete <strong>{action.project.title}</strong>, its project versions and review links? This cannot be undone.</p> : <>
            <Field label="Project name"><input className="input" name="title" required maxLength={120} defaultValue={action?.project.title} data-initial-focus /></Field>
            {!action && <Field label="Category"><select className="input" name="category">
              {Object.entries(categoryLabel).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select></Field>}
          </>}
        {error && <Callout tone="error">{error}</Callout>}
        <div className="inline-actions">
          <Button type="submit" variant={action?.kind === 'delete' ? 'danger' : 'primary'} disabled={busy}>
            {busy ? 'Working…' : claim ? 'Claim project' : action?.kind === 'delete' ? 'Delete project' : action ? 'Save name' : 'Create project'}
          </Button>
          <ActionLink variant="ghost" href="/studio">Open Studio</ActionLink>
        </div>
      </form>
    </Dialog>
  </main>;
}
