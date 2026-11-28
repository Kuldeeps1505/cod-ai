'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  Activity, ChevronRight, CircleHelp, Command, Folder, Images, LayoutGrid, ListChecks, LogOut, Menu,
  MessageSquare, PanelLeftClose, PanelLeftOpen, PencilRuler, Search, Settings, SwatchBook, Wand2,
} from 'lucide-react';
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { assetPage, listProjects, listWorkspaces, type Account, type Workspace } from '@/lib/api';
import { useResource } from '@/hooks/useResource';
import { Button, Dialog, IconButton, Loading } from '@/components/ui';

const groups = [
  { title: 'Workspace', links: [
    { title: 'Overview', href: '/dashboard', icon: LayoutGrid },
    { title: 'Projects', href: '/projects', icon: Folder },
    { title: 'AI Studio', href: '/studio', icon: Wand2 },
    { title: 'Design Editor', href: '/editor', icon: PencilRuler },
    { title: 'Assets', href: '/assets', icon: Images },
    { title: 'Brand Kits', href: '/brand-kits', icon: SwatchBook },
  ] },
  { title: 'Collaboration', links: [
    { title: 'Reviews', href: '/reviews', icon: MessageSquare },
    { title: 'Activity', href: '/activity', icon: Activity },
  ] },
  { title: 'Manage', links: [
    { title: 'Generation Jobs', href: '/jobs', icon: ListChecks },
    { title: 'Settings', href: '/settings', icon: Settings },
  ] },
];
const routes = groups.flatMap((group) => group.links);
const WorkspaceContext = createContext<{ account: Account; workspaces: Workspace[]; selected: string; refresh: () => void; updateAccount: (account: Account) => void } | null>(null);

export function useWorkspace() {
  const current = useContext(WorkspaceContext);
  if (!current) throw new Error('Workspace layout is missing.');
  return current;
}

export function ProductBrand() {
  return <span className="brand">
    <span className="brand-mark" aria-hidden="true"><Command size={17} strokeWidth={2.3} /></span>
    <span className="rail-text">CoD AI</span>
  </span>;
}

function CommandPalette({ close }: { close: () => void }) {
  const [query, setQuery] = useState('');
  const [debounced, setDebounced] = useState('');
  useEffect(() => { const clock = setTimeout(() => setDebounced(query.trim()), 180); return () => clearTimeout(clock); }, [query]);
  const projectData = useResource('palette-projects', listProjects);
  const assets = useResource(debounced, useCallback((signal) => assetPage({ search: debounced, limit: 5 }, signal), [debounced]));
  const q = query.trim().toLocaleLowerCase();
  const matches = routes.filter((entry) => entry.title.toLowerCase().includes(q));
  const projects = (projectData.value ?? []).filter((project) => project.title.toLowerCase().includes(q)).slice(0, 6);
  return <div>
    <input className="input" value={query} onChange={(event) => setQuery(event.target.value)}
      aria-label="Search the workspace" placeholder="Find a project, asset, or action…" data-initial-focus />
    <div className="command-section">
      <p className="eyebrow">Actions</p>
      <div className="command-list">
        {matches.map((entry) => <Link onClick={close} key={entry.href} href={entry.href}><span className="inline-actions"><entry.icon size={16} />{entry.title}</span><ChevronRight size={14} /></Link>)}
        {(!q || 'create project'.includes(q)) && <Link onClick={close} href="/projects?create=1">Create project <ChevronRight size={14} /></Link>}
      </div>
    </div>
    {projects.length > 0 && <div className="command-section"><p className="eyebrow">Projects</p><div className="command-list">
      {projects.map((project) => <Link key={project.id} onClick={close} href={`/projects/${project.id}`}>{project.title}<ChevronRight size={14} /></Link>)}
    </div></div>}
    {assets.value?.items.length ? <div className="command-section"><p className="eyebrow">Assets</p><div className="command-list">
      {assets.value.items.map((asset) => <Link key={asset.id} onClick={close} href={`/assets?asset=${asset.id}`}>{asset.title}<ChevronRight size={14} /></Link>)}
    </div></div> : null}
    {assets.loading && q && <Loading label="Searching assets…" />}
    {q && !matches.length && !projects.length && !assets.value?.items.length && !assets.loading && <p className="meta mt-4">No matching projects, assets, or sections.</p>}
  </div>;
}

export default function AppShell({ account, updateAccount, children, logout, busy }: {
  account: Account; updateAccount: (account: Account) => void; children: ReactNode; logout: () => void; busy: boolean;
}) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [selected, setSelected] = useState('');
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const workspaceData = useResource('workspaces', listWorkspaces);
  useEffect(() => {
    void Promise.resolve().then(() => {
      setCollapsed(localStorage.getItem('codai_rail') === 'collapsed');
      setSelected(sessionStorage.getItem(`codai_workspace_${account.id}`) ?? '');
    });
  }, [account.id]);
  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setDrawer(false);
        setPalette((value) => !value);
      }
    };
    window.addEventListener('keydown', shortcut);
    return () => window.removeEventListener('keydown', shortcut);
  }, []);
  const workspaces = workspaceData.value ?? [];
  const activeWorkspace = workspaces.find((workspace) => workspace.id === selected);
  const active = routes.find((entry) => pathname === entry.href || pathname.startsWith(entry.href + '/'));
  const badge = account.display_name.trim().split(/\s+/).slice(0, 2).map((name) => name[0]).join('').toUpperCase();
  const navigation = (compact: boolean) => <div className="rail-body">
    <div className="rail-picker">
      <label className="sr-only" htmlFor={compact ? 'workspace-mobile' : 'workspace-desktop'}>Switch workspace</label>
      <select className="input" id={compact ? 'workspace-mobile' : 'workspace-desktop'} value={activeWorkspace?.id ?? ''}
        onChange={(event) => {
          const next = event.target.value;
          setSelected(next); sessionStorage.setItem(`codai_workspace_${account.id}`, next); setDrawer(false);
        }}>
        <option value="">Personal workspace</option>
        {workspaces.map((workspace) => <option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}
      </select>
    </div>
    <nav className="rail-nav" aria-label={compact ? 'Mobile navigation' : 'Workspace navigation'}>
      {groups.map((group) => <div className="nav-group" key={group.title}>
        <p className="eyebrow nav-group-label">{group.title}</p>
        {group.links.map((entry) => <Link key={entry.href} href={entry.href} title={entry.title} aria-label={entry.title}
          onClick={() => setDrawer(false)} className="nav-link" aria-current={active?.href === entry.href ? 'page' : undefined}>
          <entry.icon aria-hidden="true" /><span className="rail-text">{entry.title}</span>
        </Link>)}
      </div>)}
    </nav>
    <div className="rail-footer">
      <span className="avatar" aria-hidden="true">{badge || 'C'}</span>
      <div className="identity rail-text"><strong>{account.display_name}</strong><span className="meta">{activeWorkspace?.role ?? 'Personal account'}</span></div>
      {(compact || !collapsed) && <IconButton variant="ghost" label="Sign out" disabled={busy} onClick={logout}><LogOut /></IconButton>}
    </div>
  </div>;
  return <WorkspaceContext.Provider value={{ account, workspaces, selected: activeWorkspace?.id ?? '', refresh: workspaceData.refresh, updateAccount }}>
    <div className="workspace" data-collapsed={collapsed}>
      <a href="#workspace-content" className="sr-link">Skip to content</a>
      <aside className="workspace-rail"><div className="rail-brand"><Link href="/dashboard" aria-label="CoD AI overview"><ProductBrand /></Link></div>{navigation(false)}</aside>
      <header className="workspace-top">
        <div className="top-crumb">
          <IconButton label="Open navigation" className="mobile-menu" variant="ghost" onClick={() => setDrawer(true)}><Menu /></IconButton>
          <IconButton label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} className="desktop-toggle" variant="ghost" onClick={() => {
            setCollapsed(!collapsed); localStorage.setItem('codai_rail', collapsed ? 'expanded' : 'collapsed');
          }}>{collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}</IconButton>
          <span className="muted crumb-parent">{activeWorkspace?.name ?? 'Workspace'}</span><ChevronRight size={13} className="crumb-parent" />
          <span>{active?.title ?? 'Overview'}</span>
        </div>
        <div className="top-actions">
          <div className="top-search">
            <Button variant="ghost" aria-label="Search" aria-keyshortcuts="Control+K Meta+K" onClick={() => setPalette(true)}>
              <Search /><span className="top-search-copy">Search</span>
            </Button>
            <kbd aria-hidden="true" className="top-search-copy">Ctrl K</kbd>
          </div>
          <Link className="control control--icon" data-variant="ghost" href="/activity" aria-label="Review activity"><Activity size={17} /></Link>
          <Link className="control control--icon" data-variant="ghost" href="/settings" aria-label="Account settings"><CircleHelp size={17} /></Link>
        </div>
      </header>
      <div className="workspace-stage" id="workspace-content" tabIndex={-1}>{children}</div>
      <Dialog title="CoD AI workspace" open={drawer} onClose={() => setDrawer(false)} drawer>{navigation(true)}</Dialog>
      <Dialog title="Search workspace" open={palette} onClose={() => setPalette(false)}><CommandPalette close={() => setPalette(false)} /></Dialog>
    </div>
  </WorkspaceContext.Provider>;
}
