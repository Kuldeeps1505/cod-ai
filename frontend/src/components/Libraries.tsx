'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Archive, Download, LayoutGrid, List, PencilRuler, Plus, Search, Upload } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { useWorkspace } from '@/components/layout/AppShell';
import { ActionLink, Button, Callout, Dialog, Empty, Field, Heading, IconButton, Loading, Preview } from '@/components/ui';
import { useResource } from '@/hooks/useResource';
import {
  archiveAsset, assetPage, assetUrl, createBrandKit, errorMessage, listBrandKits, recentReviewActivity,
  updateBrandKit, uploadAsset, type BrandKit, type GalleryAsset,
} from '@/lib/api';
import { dateLabel, fileSize } from '@/lib/format';

export function AssetLibrary() {
  const params = useSearchParams();
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState('');
  const [kind, setKind] = useState('all');
  const [sort, setSort] = useState('recent');
  const [archived, setArchived] = useState(false);
  const [layout, setLayout] = useState('grid');
  const [cursors, setCursors] = useState<string[]>(['']);
  const [chosen, setChosen] = useState<string | null>(params.get('asset'));
  const [archive, setArchive] = useState<GalleryAsset>();
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const after = cursors.at(-1);
  useEffect(() => { const timer = setTimeout(() => { setSearch(query); setCursors(['']); }, 220); return () => clearTimeout(timer); }, [query]);
  const loader = useCallback((signal: AbortSignal) => assetPage({ search, kind, sort, archived, after }, signal),
    [search, kind, sort, archived, after]);
  const page = useResource(JSON.stringify([search, kind, sort, archived, after]), loader);
  const isId = Boolean(chosen && /^[a-f0-9]{32}$/.test(chosen));
  const results = page.value?.items ?? [];
  const preview = results.find((asset) => asset.id === chosen);
  const previewIsImage = !preview || preview.mime_type.startsWith('image/');

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = new FormData(event.currentTarget).get('file');
    if (!(file instanceof File) || !file.size || busy) return;
    if (file.size > 10 * 1024 * 1024) { setError('Choose an image no larger than 10 MB.'); return; }
    setBusy(true); setError('');
    try { await uploadAsset(file); setUploading(false); page.refresh(); }
    catch (cause) { setError(errorMessage(cause, 'Upload could not be completed.')); }
    finally { setBusy(false); }
  }
  async function archiveSelected() {
    if (!archive || busy) return;
    setBusy(true); setError('');
    try { await archiveAsset(archive.id, !archived); setArchive(undefined); setChosen(null); page.refresh(); }
    catch (cause) { setError(errorMessage(cause, 'Could not update the asset.')); }
    finally { setBusy(false); }
  }
  return <main className="sheet">
    <Heading title="Assets" description="Find, preview, and reuse images and exports."><Button variant="primary" onClick={() => { setUploading(true); setError(''); }}><Upload /> Upload image</Button></Heading>
    <div className="toolbar-row">
      <div className="search-field search-box"><Search size={16} /><input className="input" value={query} aria-label="Search assets"
        placeholder="Search assets" maxLength={120} onChange={(event) => setQuery(event.target.value)} /></div>
      <select className="input" aria-label="Asset type" value={kind} onChange={(event) => { setKind(event.target.value); setCursors(['']); }}>
        <option value="all">All types</option><option value="image">Images</option><option value="export">Exports</option>
      </select>
      <select className="input" aria-label="Sort assets" value={sort} onChange={(event) => { setSort(event.target.value); setCursors(['']); }}>
        <option value="recent">Newest first</option><option value="oldest">Oldest first</option>
      </select>
      <Button aria-pressed={archived} onClick={() => { setArchived(!archived); setCursors(['']); }}><Archive /> {archived ? 'Archived only' : 'Archived'}</Button>
      <IconButton aria-pressed={layout === 'grid'} label="Grid view" onClick={() => setLayout('grid')}><LayoutGrid /></IconButton>
      <IconButton aria-pressed={layout === 'list'} label="List view" onClick={() => setLayout('list')}><List /></IconButton>
    </div>
    {page.error && <Callout tone="error">{page.error} <Button onClick={page.refresh}>Try again</Button></Callout>}
    {page.loading && !page.value ? <Loading label="Loading assets…" /> : results.length ? <div className={layout === 'grid' ? 'project-grid asset-grid' : 'project-list'}>
      {results.map((asset) => <article key={asset.id} className="project-card">
        <button type="button" className="project-cover w-full" onClick={() => setChosen(asset.id)} aria-label={`Preview ${asset.title}`}>
          {asset.mime_type.startsWith('image/') ? <Preview src={assetUrl(asset.id)} alt={asset.title} /> : <div className="preview"><Archive size={22} /></div>}
        </button>
        <div className="project-card-info"><div className="project-copy"><button className="project-title text-left" onClick={() => setChosen(asset.id)}>{asset.title}</button>
          <p className="meta">{asset.width && asset.height ? `${asset.width} × ${asset.height} · ` : ''}{fileSize(asset.size_bytes)}</p></div>
          <IconButton label={archived ? 'Restore asset' : 'Archive asset'} onClick={() => { setArchive(asset); setError(''); }}><Archive /></IconButton>
        </div><p className="project-date meta">{dateLabel(asset.created_at)}</p>
      </article>)}
    </div> : !page.error && <Empty title={archived ? 'No archived assets' : 'No matching assets'} detail="Try another filter, upload an image, or generate a design in Studio." />}
    {(cursors.length > 1 || page.value?.next_cursor) && <div className="pagination">
      <Button disabled={cursors.length <= 1} onClick={() => setCursors((value) => value.slice(0, -1))}>Previous</Button>
      <Button disabled={!page.value?.next_cursor} onClick={() => setCursors((value) => [...value, page.value!.next_cursor!])}>Next</Button>
    </div>}
    <Dialog open={isId} onClose={() => setChosen(null)} title={preview?.title ?? 'Asset preview'} wide>
      {isId && chosen && <>
        {previewIsImage && <Preview src={assetUrl(chosen)} alt={preview?.title ?? 'Saved design'} fit="contain" priority />}
        <div className="inline-actions mt-4">
          <a className="control" href={assetUrl(chosen, true)}><Download /> Download</a>
          {previewIsImage && <ActionLink href={`/editor?asset=${chosen}`}><PencilRuler /> Open in editor</ActionLink>}
        </div>
      </>}
    </Dialog>
    <Dialog open={uploading || !!archive} onClose={() => { if (!busy) { setUploading(false); setArchive(undefined); } }}
      title={archive ? (archived ? 'Restore asset' : 'Archive asset?') : 'Upload image'}>
      {archive ? <div className="form-stack"><p>{archived ? 'Return this asset to the library.' : 'Hide this asset from the library. Existing designs and protected downloads will still work.'}</p>
        {error && <Callout tone="error">{error}</Callout>}
        <Button variant="primary" disabled={busy} onClick={() => void archiveSelected()}>{archived ? 'Restore asset' : 'Archive asset'}</Button>
      </div> : <form className="form-stack" onSubmit={upload}>
        <Field label="Image file"><input className="input" type="file" name="file" accept="image/png,image/jpeg,image/webp" required /></Field>
        <p className="meta">PNG, JPEG, or WebP up to 10 MB.</p>{error && <Callout tone="error">{error}</Callout>}
        <Button variant="primary" type="submit" disabled={busy}>{busy ? 'Uploading…' : 'Upload image'}</Button>
      </form>}
    </Dialog>
  </main>;
}

export function BrandLibrary() {
  const { selected } = useWorkspace();
  const assets = useResource('kit-logos', useCallback((signal) => assetPage({ kind: 'image', limit: 30 }, signal), []));
  const resource = useResource('kit-list', listBrandKits);
  const [editing, setEditing] = useState<BrandKit | 'new'>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const kit = editing === 'new' ? undefined : editing;
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const value = (name: string) => String(form.get(name) ?? '').trim();
    const words = (name: string) => value(name).split(',').map((item) => item.trim()).filter(Boolean);
    const palette = words('palette');
    if (palette.length > 12 || palette.some((color) => !/^#[a-f0-9]{6}$/i.test(color))) { setError('Use up to 12 six-digit hex colors, separated by commas.'); return; }
    setBusy(true); setError('');
    const fields = { workspace_id: kit?.workspace_id ?? (selected || null), name: value('name'), palette,
      typography: value('typography'), guidelines: value('guidelines'), audience: value('audience'),
      preferred_styles: words('preferred'), prohibited_elements: words('restricted'), logo_asset_id: value('logo') || null };
    try { if (kit) await updateBrandKit(kit.id, fields); else await createBrandKit(fields); setEditing(undefined); resource.refresh(); }
    catch (cause) { setError(errorMessage(cause, 'Brand kit could not be saved.')); }
    finally { setBusy(false); }
  }
  const kits = (resource.value ?? []).filter((entry) => (entry.workspace_id ?? '') === selected);
  return <main className="sheet">
    <Heading title="Brand kits" description="Keep logos, colors, and visual guidance ready for your next brief.">
      <Button variant="primary" onClick={() => { setEditing('new'); setError(''); }}><Plus /> New brand kit</Button>
    </Heading>
    {notice && <p className="meta mb-3" role="status">{notice}</p>}
    {resource.error ? <Callout tone="error">{resource.error}</Callout> : resource.loading && !resource.value ? <Loading /> : kits.length ? <div className="surface-list">
      {kits.map((item) => <article className="kit-row" key={item.id}>
        {item.logo_asset_id && <div className="kit-logo"><Preview src={assetUrl(item.logo_asset_id)} fit="contain" alt={`${item.name} logo`} /></div>}
        <div className="min-w-0 flex-1"><h2 className="font-semibold">{item.name}</h2><p className="meta">{item.typography || item.audience || 'Brand guidance'}</p>
          <div className="inline-actions mt-2">{item.palette.map((color, index) => <button key={index} type="button" className="color-copy"
            aria-label={`Copy ${color}`} title={color} style={{ backgroundColor: color }} onClick={() => {
              navigator.clipboard.writeText(color).then(() => setNotice(`Copied ${color}.`)).catch(() => setNotice(`Color value ${color}`));
            }} />)}</div>
        </div><Button onClick={() => { setEditing(item); setError(''); }}>Edit kit</Button>
      </article>)}
    </div> : <Empty title="Create a brand kit" detail="Set your palette and guidance once, then attach the kit to projects that use it." />}
    <Dialog open={!!editing} onClose={() => { if (!busy) setEditing(undefined); }} title={kit ? 'Edit brand kit' : 'Create brand kit'}>
      <form className="form-stack" onSubmit={save}>
        <Field label="Brand name"><input className="input" name="name" maxLength={120} required defaultValue={kit?.name} /></Field>
        <Field label="Color palette"><input className="input" name="palette" placeholder="#265540, #fffefa" defaultValue={kit?.palette.join(', ')} /></Field>
        <Field label="Logo image"><select className="input" name="logo" defaultValue={kit?.logo_asset_id ?? ''}>
          <option value="">No logo</option>{kit?.logo_asset_id && !assets.value?.items.some((item) => item.id === kit.logo_asset_id) && <option value={kit.logo_asset_id}>Current logo</option>}
          {assets.value?.items.map((item) => <option value={item.id} key={item.id}>{item.title}</option>)}
        </select></Field>
        <Field label="Font preferences"><input className="input" name="typography" maxLength={500} defaultValue={kit?.typography} /></Field>
        <Field label="Target audience"><input className="input" name="audience" maxLength={500} defaultValue={kit?.audience} /></Field>
        <Field label="Preferred styles (comma separated)"><input className="input" name="preferred" defaultValue={kit?.preferred_styles?.join(', ')} /></Field>
        <Field label="Restricted styles (comma separated)"><input className="input" name="restricted" defaultValue={kit?.prohibited_elements?.join(', ')} /></Field>
        <Field label="Brand guidelines"><textarea className="input" name="guidelines" rows={3} maxLength={2000} defaultValue={kit?.guidelines} /></Field>
        {error && <Callout tone="error">{error}</Callout>}<Button type="submit" variant="primary" disabled={busy}>{busy ? 'Saving…' : 'Save brand kit'}</Button>
      </form>
    </Dialog>
  </main>;
}

export function ReviewIndex({ activity = false }: { activity?: boolean }) {
  const data = useResource('review-activity', recentReviewActivity);
  return <main className="sheet"><Heading title={activity ? 'Activity' : 'Reviews'}
    description={activity ? 'Recent feedback across projects you can access.' : 'Open a project to read feedback, review a version, and approve changes.'} />
    {data.error ? <Callout tone="error">{data.error}</Callout> : data.loading ? <Loading /> : data.value?.length ? <ul className="surface-list">
      {data.value.map((review) => <li className="overview-line" key={review.id}><Link href={`/projects/${review.project_id}?tab=reviews`}>
        <strong>{review.title}</strong><span className="meta block">{review.reviewer_name || 'Guest reviewer'} · Version {review.version_number}</span>
      </Link><span className="meta">{dateLabel(review.created_at)}</span></li>)}
    </ul> : <Empty title="No feedback yet" detail="Create a version-scoped review link from a project to invite feedback."><ActionLink href="/projects">Open projects</ActionLink></Empty>}
  </main>;
}
