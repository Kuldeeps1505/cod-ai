'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowDown, ArrowLeft, ArrowUp, Copy, Download, Eye, EyeOff, ImagePlus, Lock, Maximize, Minus, Plus, Redo2, Square, Trash2, Type, Undo2, Unlock } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { ActionLink, Button, Callout, Dialog, Empty, Field, Heading, IconButton, Loading, Preview } from '@/components/ui';
import { useResource } from '@/hooks/useResource';
import { ApiIssue, errorMessage, getDesignProject, listBrandKits, listProjects, loadEditor, saveEditor, uploadAsset, type EditorDocument, type EditorLayer } from '@/lib/api';
import { clearCanvasCache, makeLayer, paint } from '@/features/editor/canvas';

const sizes: Record<string, [number, number]> = { Square: [1080, 1080], Story: [1080, 1920], Landscape: [1280, 720] };
type Draft = { design: EditorDocument; past: EditorDocument[]; future: EditorDocument[] };
type Drag = { id: string; kind: 'move' | 'resize'; x: number; y: number; currentX: number; currentY: number; scale: number };

function EditorProjectPicker({ asset }: { asset?: string }) {
  const router = useRouter();
  const projects = useResource('editor-projects', listProjects);
  return <main className="sheet">
    <Heading title="Design editor" description="Choose a personal project to open its editable artboard." />
    {projects.error ? <Callout tone="error">{projects.error}</Callout> : projects.loading ? <Loading /> :
      projects.value?.some((project) => !project.workspace_id) ? <div className="toolbar-row">
        <Field label="Personal project"><select className="input" defaultValue="" onChange={(event) => {
          if (event.target.value) router.push(`/editor?${new URLSearchParams({ project: event.target.value, ...(asset ? { asset } : {}) })}`);
        }}><option value="">Choose project…</option>
          {projects.value.filter((project) => !project.workspace_id).map((project) => <option value={project.id} key={project.id}>{project.title}</option>)}
        </select></Field>
      </div> : <Empty title="Create a personal project" detail="An artboard is saved with its project. Project activity and review links stay with the project.">
        <ActionLink href="/projects?create=1">New project</ActionLink></Empty>}
  </main>;
}

export default function DesignEditor({ project, asset }: { project: string; asset?: string }) {
  if (!project) return <EditorProjectPicker asset={asset} />;
  if (!/^[0-9a-f]{32}$/.test(project)) return <main className="sheet"><Empty title="Editor unavailable" detail="Choose a valid personal project." /></main>;
  return <CanvasWorkspace project={project} incoming={asset && /^[0-9a-f]{32}$/.test(asset) ? asset : undefined} />;
}

function CanvasWorkspace({ project, incoming }: { project: string; incoming?: string }) {
  const [draft, setDraft] = useState<Draft>();
  const [selected, setSelected] = useState('');
  const [revision, setRevision] = useState(0);
  const [saved, setSaved] = useState('');
  const [busy, setBusy] = useState(false);
  const [paintedDocument, setPaintedDocument] = useState<EditorDocument>();
  const [imageIssue, setImageIssue] = useState(false);
  const [saveIssue, setSaveIssue] = useState('');
  const [loadIssue, setLoadIssue] = useState('');
  const [notice, setNotice] = useState('');
  const [conflict, setConflict] = useState(false);
  const [zoom, setZoom] = useState(100);
  const [fit, setFit] = useState(true);
  const [safeZone, setSafeZone] = useState(false);
  const [preview, setPreview] = useState('');
  const [resetPrompt, setResetPrompt] = useState(false);
  const [drag, setDrag] = useState<Drag>();
  const canvas = useRef<HTMLCanvasElement>(null);
  const upload = useRef<HTMLInputElement>(null);
  const request = useRef<AbortController | null>(null);
  const inFlight = useRef(false);
  const projectData = useResource(project, useCallback((signal) => getDesignProject(project, signal), [project]));
  const kits = useResource('editor-colors', listBrandKits);
  const colors = [...new Set((kits.value ?? []).flatMap((kit) => kit.palette))].slice(0, 14);
  const design = draft?.design;
  const painted = !!design && paintedDocument === design;
  const layer = design?.layers.find((item) => item.id === selected);
  const dirty = !!design && saved !== JSON.stringify(design);
  const selectedVisible = !!layer && !layer.hidden;

  const load = useCallback((insert?: string) => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    return loadEditor(project, controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      const document = result.document;
      setSaved(JSON.stringify(document)); setRevision(result.revision);
      const imported = insert && !document.layers.some((item) => item.asset_id === insert) && document.layers.length < 24 ? makeLayer('image', insert) : undefined;
      setSelected(imported?.id ?? '');
      setDraft({ design: imported ? { ...document, layers: [...document.layers, imported] } : document, past: imported ? [document] : [], future: [] });
      setLoadIssue(''); setSaveIssue(''); setConflict(false); setNotice('');
    }).catch((cause) => { if (!controller.signal.aborted) setLoadIssue(errorMessage(cause, 'Could not open the editor.')); });
  }, [project]);

  useEffect(() => {
    void load(incoming);
    return () => { request.current?.abort(); clearCanvasCache(); };
  }, [incoming, load]);

  useEffect(() => {
    if (!design || !canvas.current) return;
    let cancelled = false;
    const element = canvas.current;
    void paint(element, design, () => cancelled).then((missing) => {
      if (!cancelled) { setPaintedDocument(design); setImageIssue(missing); }
    });
    return () => { cancelled = true; };
  }, [design]);

  function mutate(transform: (document: EditorDocument) => EditorDocument) {
    setDraft((value) => {
      if (!value) return value;
      const design = transform(value.design);
      if (design === value.design) return value;
      return { design, past: [...value.past.slice(-29), value.design], future: [] };
    });
    setNotice('');
  }

  function edit(id: string, changes: Partial<EditorLayer>) {
    mutate((document) => ({ ...document, layers: document.layers.map((item) => item.id === id ? { ...item, ...changes } : item) }));
  }

  function add(type: EditorLayer['type'], asset: string | null = null) {
    if (!design || design.layers.length >= 24) return;
    const next = makeLayer(type, asset);
    mutate((document) => document.layers.length < 24 ? { ...document, layers: [...document.layers, next] } : document);
    setSelected(next.id);
  }

  const undo = useCallback(() => setDraft((value) => !value?.past.length ? value : ({
    design: value.past.at(-1)!, past: value.past.slice(0, -1), future: [value.design, ...value.future],
  })), []);
  const redo = useCallback(() => setDraft((value) => !value?.future.length ? value : ({
    design: value.future[0], past: [...value.past, value.design], future: value.future.slice(1),
  })), []);

  const save = useCallback(async () => {
    if (!design || inFlight.current || conflict || !dirty) return;
    inFlight.current = true; setBusy(true); setSaveIssue('');
    try {
      const result = await saveEditor(project, design, revision);
      setSaved(JSON.stringify(design)); setRevision(result.revision); setNotice('Design saved.');
    } catch (cause) {
      setConflict(cause instanceof ApiIssue && cause.code === 'DOCUMENT_CHANGED');
      setSaveIssue(errorMessage(cause, 'Saving failed. Retry before leaving the editor.'));
    } finally { inFlight.current = false; setBusy(false); }
  }, [conflict, design, dirty, project, revision]);

  useEffect(() => {
    if (!dirty || busy || conflict || saveIssue) return;
    const timer = setTimeout(() => void save(), 800);
    return () => clearTimeout(timer);
  }, [busy, conflict, dirty, save, saveIssue]);

  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      if (!(event.metaKey || event.ctrlKey)) return;
      const key = event.key.toLowerCase();
      if (key === 's') { event.preventDefault(); void save(); }
      if (key === 'z' && !(event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement)) {
        event.preventDefault(); if (event.shiftKey) redo(); else undo();
      }
    };
    window.addEventListener('keydown', keys);
    return () => window.removeEventListener('keydown', keys);
  }, [redo, save, undo]);

  useEffect(() => {
    if (!dirty) return;
    const before = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    const navigate = (event: MouseEvent) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0 || !(event.target instanceof Element)) return;
      const link = event.target.closest<HTMLAnchorElement>('a[href]');
      if (!link || link.target || link.hasAttribute('download') || link.href === location.href || link.hash === '#workspace-content') return;
      if (!window.confirm('This design has unsaved edits. Leave the editor?')) { event.preventDefault(); event.stopPropagation(); }
    };
    window.addEventListener('beforeunload', before);
    document.addEventListener('click', navigate, true);
    return () => { window.removeEventListener('beforeunload', before); document.removeEventListener('click', navigate, true); };
  }, [dirty]);

  const clamp = (number: number, lower: number, upper: number) => Math.max(lower, Math.min(upper, Math.round(number)));
  function startDrag(event: ReactPointerEvent<HTMLElement>, target: EditorLayer, kind: Drag['kind']) {
    if (target.locked || !canvas.current || !design || event.button !== 0) return;
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);
    setSelected(target.id);
    setDrag({ id: target.id, kind, x: event.clientX, y: event.clientY, currentX: 0, currentY: 0,
      scale: design.width / canvas.current.getBoundingClientRect().width });
  }
  function finishDrag() {
    const active = design?.layers.find((item) => item.id === drag?.id);
    if (active && drag) {
      const dx = drag.currentX * drag.scale;
      const dy = drag.currentY * drag.scale;
      if (dx || dy) edit(active.id, drag.kind === 'move' ?
        { x: clamp(active.x + dx, -4096, 4096), y: clamp(active.y + dy, -4096, 4096) } :
        { width: clamp(active.width + dx, 1, 4096), height: clamp(active.height + dy, 1, 4096) });
    }
    setDrag(undefined);
  }
  function exportImage() {
    if (!canvas.current || imageIssue || !painted) return;
    const link = document.createElement('a');
    link.download = 'codai-design.png'; link.href = canvas.current.toDataURL('image/png'); link.click();
  }

  if (!design) return <main className="sheet">
    <Heading title="Design editor" />
    {loadIssue ? <Callout tone="error">{loadIssue} <Button onClick={() => void load(incoming)}>Try again</Button></Callout> : <Loading label="Opening design…" />}
  </main>;

  const moveLayer = (step: number) => mutate((value) => {
    const index = value.layers.findIndex((item) => item.id === selected);
    const next = index + step;
    if (index < 0 || next < 0 || next >= value.layers.length) return value;
    const layers = value.layers.slice();
    [layers[index], layers[next]] = [layers[next], layers[index]];
    return { ...value, layers };
  });
  return <main className="editor">
    <header className="editor-head">
      <div className="inline-actions">
        <Link className="control control--icon" data-variant="ghost" href={`/projects/${project}`} aria-label="Back to project"><ArrowLeft /></Link>
        <div><h1>{projectData.value?.title ?? 'Design editor'}</h1><p className="meta" role="status">{conflict ? 'Conflict' : busy ? 'Saving…' : dirty ? 'Unsaved changes' : 'Saved'}</p></div>
      </div>
      <div className="inline-actions">
        <IconButton label="Undo" disabled={!draft?.past.length} onClick={undo}><Undo2 /></IconButton>
        <IconButton label="Redo" disabled={!draft?.future.length} onClick={redo}><Redo2 /></IconButton>
        <Button disabled={!dirty || busy || conflict} onClick={() => void save()}>Save design</Button>
        <Button disabled={!painted || imageIssue} onClick={() => { if (canvas.current) setPreview(canvas.current.toDataURL()); }}>Preview</Button>
        <Button variant="primary" disabled={!painted || imageIssue} onClick={exportImage}><Download /> Export PNG</Button>
      </div>
    </header>
    {(saveIssue || loadIssue || imageIssue || notice) && <div className="editor-notice">
      {saveIssue && <Callout tone="error">{saveIssue} <div className="inline-actions mt-2">{conflict ? <Button onClick={() => setResetPrompt(true)}>Reload latest</Button> :
        <Button onClick={() => void save()}>Retry save</Button>}</div></Callout>}
      {loadIssue && <Callout tone="error">{loadIssue}</Callout>}
      {imageIssue && <Callout tone="warning">An image layer is missing. Replace or hide it before exporting.</Callout>}
      {notice && !dirty && <p className="meta" role="status">{notice}</p>}
    </div>}
    <div className="editor-grid">
      <aside className="editor-tools">
        <h2 className="eyebrow">Tools</h2>
        <div className="editor-add inline-actions">
          <IconButton label="Add text" disabled={design.layers.length >= 24} onClick={() => add('text')}><Type /></IconButton>
          <IconButton label="Add rectangle" disabled={design.layers.length >= 24} onClick={() => add('shape')}><Square /></IconButton>
          <IconButton label="Upload image layer" disabled={design.layers.length >= 24} onClick={() => upload.current?.click()}><ImagePlus /></IconButton>
          <input ref={upload} type="file" className="hidden" aria-label="Image layer file" accept="image/png,image/jpeg,image/webp" onChange={async (event) => {
            const file = event.target.files?.[0]; event.target.value = '';
            if (!file) return;
            try { add('image', await uploadAsset(file)); } catch (cause) { setLoadIssue(errorMessage(cause, 'Could not upload image.')); }
          }} />
        </div>
        <h2 className="eyebrow mt-4">Layers</h2>
        {design.layers.length ? <ol className="editor-layers">{[...design.layers].reverse().map((item) =>
          <li key={item.id}><button className="layer-select" type="button" aria-pressed={item.id === selected} onClick={() => setSelected(item.id)}>
            {item.type === 'text' ? <Type size={13} /> : item.type === 'shape' ? <Square size={13} /> : <ImagePlus size={13} />}
            <span>{item.type === 'text' ? item.text.split('\n')[0] || 'Text layer' : item.type === 'shape' ? 'Rectangle' : 'Image'}</span>{item.locked && <Lock size={12} />}{item.hidden && <EyeOff size={12} />}</button></li>)}</ol> :
          <p className="meta mt-2">Add a text, image, or shape layer.</p>}
      </aside>
      <section className="editor-stage" aria-label="Artboard">
        <div className="artboard-frame" style={{ width: fit ? `min(100%, ${Math.min(640, 540 * design.width / design.height)}px)` : `${design.width * zoom / 100}px` }}>
          <canvas ref={canvas} width={design.width} height={design.height} className="artboard" aria-label="Design canvas" />
          {safeZone && <div className="artboard-safe" aria-hidden="true" />}
          {design.layers.filter((item) => !item.hidden).map((item) => {
            const moving = drag?.id === item.id && drag.kind === 'move';
            const resizing = drag?.id === item.id && drag.kind === 'resize';
            return <div key={item.id} aria-hidden="true" className="layer-handle" data-selected={item.id === selected} data-locked={item.locked}
              style={{ left: `${(item.x + (moving ? drag.currentX * drag.scale : 0)) / design.width * 100}%`,
                top: `${(item.y + (moving ? drag.currentY * drag.scale : 0)) / design.height * 100}%`,
                width: `${Math.max(1, item.width + (resizing ? drag.currentX * drag.scale : 0)) / design.width * 100}%`,
                height: `${Math.max(1, item.height + (resizing ? drag.currentY * drag.scale : 0)) / design.height * 100}%`,
                transform: `rotate(${item.rotation ?? 0}deg)` }}
              onPointerDown={(event) => startDrag(event, item, 'move')}
              onPointerMove={(event) => { if (drag?.id === item.id) setDrag({ ...drag, currentX: event.clientX - drag.x, currentY: event.clientY - drag.y }); }}
              onPointerUp={finishDrag} onPointerCancel={() => setDrag(undefined)}>
              {item.id === selected && !item.locked && <span className="resize-handle" onPointerDown={(event) => startDrag(event, item, 'resize')} />}
            </div>;
          })}
        </div>
      </section>
      <aside className="editor-properties">
        <h2 className="eyebrow">Properties</h2>
        {layer ? <>
          <div className="inline-actions mt-2">
            <IconButton label={layer.hidden ? 'Show layer' : 'Hide layer'} onClick={() => edit(layer.id, { hidden: !layer.hidden })}>{layer.hidden ? <EyeOff /> : <Eye />}</IconButton>
            <IconButton label={layer.locked ? 'Unlock layer' : 'Lock layer'} onClick={() => edit(layer.id, { locked: !layer.locked })}>{layer.locked ? <Lock /> : <Unlock />}</IconButton>
            <IconButton label="Duplicate layer" disabled={design.layers.length >= 24} onClick={() => {
              const copied = { ...layer, id: crypto.randomUUID().replace(/-/g, ''), x: Math.min(4096, layer.x + 15), y: Math.min(4096, layer.y + 15) };
              mutate((value) => ({ ...value, layers: [...value.layers, copied] })); setSelected(copied.id);
            }}><Copy /></IconButton>
            <IconButton label="Remove layer" disabled={layer.locked} onClick={() => { mutate((value) => ({ ...value, layers: value.layers.filter((item) => item.id !== selected) })); setSelected(''); }}><Trash2 /></IconButton>
          </div>
          <div className="property-grid">
            {([['x', 'X', -4096, 4096], ['y', 'Y', -4096, 4096], ['width', 'Width', 1, 4096], ['height', 'Height', 1, 4096], ['rotation', 'Rotation', -360, 360]] as const)
              .map(([key, label, min, max]) => <Field key={key} label={label}><input className="input" type="number" min={min} max={max}
                disabled={layer.locked} value={layer[key] ?? 0} onChange={(event) => edit(layer.id, { [key]: clamp(Number(event.target.value), min, max) })} /></Field>)}
            <Field label="Opacity (%)"><input className="input" type="number" min={0} max={100} disabled={layer.locked}
              value={Math.round((layer.opacity ?? 1) * 100)} onChange={(event) => edit(layer.id, { opacity: clamp(Number(event.target.value), 0, 100) / 100 })} /></Field>
          </div>
          {selectedVisible && layer.type === 'text' && <div className="stacked mt-3">
            <Field label="Layer text"><textarea className="input" rows={3} maxLength={500} disabled={layer.locked} value={layer.text} onChange={(event) => edit(layer.id, { text: event.target.value })} /></Field>
            <Field label="Font family"><select className="input" disabled={layer.locked} value={layer.font} onChange={(event) => edit(layer.id, { font: event.target.value as EditorLayer['font'] })}>
              <option value="sans-serif">Sans serif</option><option value="serif">Serif</option><option value="monospace">Monospace</option></select></Field>
            <Field label="Font size"><input className="input" type="number" min={8} max={300} disabled={layer.locked} value={layer.font_size}
              onChange={(event) => edit(layer.id, { font_size: clamp(Number(event.target.value), 8, 300) })} /></Field>
          </div>}
          {layer.type === 'image' ? <div className="mt-3"><Field label="Image crop"><select className="input" disabled={layer.locked} value={layer.fit}
            onChange={(event) => edit(layer.id, { fit: event.target.value as EditorLayer['fit'] })}><option value="cover">Crop to fill</option><option value="contain">Fit whole image</option></select></Field></div> :
            <div className="inline-actions mt-3"><Field label="Layer color"><input type="color" disabled={layer.locked} value={layer.color} onChange={(event) => edit(layer.id, { color: event.target.value })} /></Field>
              {colors.map((color) => <button key={color} className="color-copy" title={color} aria-label={`Use brand color ${color}`}
                disabled={layer.locked} style={{ backgroundColor: color }} onClick={() => edit(layer.id, { color })} />)}</div>}
          <div className="inline-actions mt-3">
            <IconButton label="Send layer back" disabled={layer.locked} onClick={() => moveLayer(-1)}><ArrowDown /></IconButton>
            <IconButton label="Bring layer forward" disabled={layer.locked} onClick={() => moveLayer(1)}><ArrowUp /></IconButton>
          </div>
        </> : <p className="meta mt-2">Select a layer to adjust its size, position, or appearance.</p>}
      </aside>
    </div>
    <footer className="editor-foot">
      <div className="inline-actions"><span className="meta">{design.width} × {design.height}</span>
        <select className="input" aria-label="Canvas size" value={Object.keys(sizes).find((name) => sizes[name].join('x') === `${design.width}x${design.height}`) ?? ''}
          onChange={(event) => { const size = sizes[event.target.value]; if (size) mutate((value) => ({ ...value, width: size[0], height: size[1] })); }}>
          <option value="" disabled>Custom</option>{Object.keys(sizes).map((name) => <option key={name}>{name}</option>)}</select>
        <Button aria-pressed={safeZone} onClick={() => setSafeZone(!safeZone)}>Safe zone</Button>
      </div>
      <div className="inline-actions"><IconButton label="Zoom out" onClick={() => { setFit(false); setZoom(Math.max(20, zoom - 20)); }}><Minus /></IconButton>
        <span className="meta">{fit ? 'Fit' : `${zoom}%`}</span>
        <IconButton label="Zoom in" onClick={() => { setFit(false); setZoom(Math.min(200, zoom + 20)); }}><Plus /></IconButton>
        <IconButton label="Fit canvas" onClick={() => setFit(true)}><Maximize /></IconButton>
      </div>
    </footer>
    <Dialog open={!!preview} onClose={() => setPreview('')} title="Design preview" wide>
      {preview && <Preview src={preview} alt="Artboard preview" fit="contain" />}
    </Dialog>
    <Dialog open={resetPrompt} title="Reload latest version?" onClose={() => setResetPrompt(false)}>
      <p>Your local edits will be discarded. Export first if you need to keep a copy.</p>
      <Button variant="danger" className="mt-4" onClick={() => { setResetPrompt(false); void load(); }}>Discard edits and reload</Button>
    </Dialog>
  </main>;
}
