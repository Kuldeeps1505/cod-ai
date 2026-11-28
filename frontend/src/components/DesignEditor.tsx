'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { assetUrl, errorMessage, listBrandKits, loadEditor, saveEditor, uploadAsset, type EditorDocument, type EditorLayer } from '@/lib/api';

const sizes = { Square: [1080, 1080], Story: [1080, 1920], Landscape: [1280, 720] };
const base: EditorDocument = { width: 1080, height: 1080, layers: [] };
const control = 'rounded-md border border-gray-300 bg-white px-2 py-1 text-sm disabled:opacity-40';

function loadImage(id: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error('A layer image could not be loaded.'));
    image.crossOrigin = 'use-credentials';
    image.src = assetUrl(id);
  });
}

export default function DesignEditor({ project }: { project: string }) {
  const [design, setDesign] = useState(base);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState('');
  const [past, setPast] = useState<EditorDocument[]>([]);
  const [future, setFuture] = useState<EditorDocument[]>([]);
  const [safeZone, setSafeZone] = useState(false);
  const [colors, setColors] = useState<string[]>([]);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const layer = design.layers.find((item) => item.id === selected);

  useEffect(() => {
    if (!project) return;
    let active = true;
    loadEditor(project).then((result) => {
      if (active) { setDesign(result.document); setRevision(result.revision); }
    }).catch((cause) => { if (active) setError(errorMessage(cause, 'Editor could not be loaded.')); });
    listBrandKits().then((value) => {
      if (active) setColors([...new Set(value.flatMap((kit) => kit.palette))]);
    }).catch(() => {});
    return () => { active = false; };
  }, [project]);

  useEffect(() => {
    let active = true;
    async function paint() {
      const context = canvas.current?.getContext('2d');
      if (!context) return;
      const layers = await Promise.all(design.layers.map(async (item) => {
        const image = item.asset_id ? await loadImage(item.asset_id) : null;
        return { item, image };
      }));
      if (!active) return;
      context.clearRect(0, 0, design.width, design.height);
      context.fillStyle = '#ffffff';
      context.fillRect(0, 0, design.width, design.height);
      for (const { item, image } of layers) {
        context.save();
        context.beginPath();
        context.rect(item.x, item.y, item.width, item.height);
        context.clip();
        context.fillStyle = item.color;
        if (image) {
          const fit = item.fit === 'cover' ? Math.max : Math.min;
          const scale = fit(item.width / image.naturalWidth, item.height / image.naturalHeight);
          const w = image.naturalWidth * scale; const h = image.naturalHeight * scale;
          context.drawImage(image, item.x + (item.width - w) / 2, item.y + (item.height - h) / 2, w, h);
        } else if (item.type === 'text') {
          context.font = `${item.font_size}px ${item.font}`;
          context.textBaseline = 'top';
          item.text.split('\n').forEach((line, index) =>
            context.fillText(line, item.x, item.y + index * item.font_size * 1.2, item.width));
        } else context.fillRect(item.x, item.y, item.width, item.height);
        context.restore();
      }
    }
    paint().catch((cause) => { if (active) setError(errorMessage(cause, 'A layer could not be rendered.')); });
    return () => { active = false; };
  }, [design]);

  function change(next: EditorDocument) {
    setPast((items) => [...items.slice(-29), design]); setFuture([]); setDesign(next); setStatus('');
  }
  function edit(patch: Partial<EditorLayer>) {
    change({ ...design, layers: design.layers.map((item) => item.id === selected ? { ...item, ...patch } : item) });
  }
  function add(type: EditorLayer['type'], asset: string | null = null) {
    const id = crypto.randomUUID().replace(/-/g, '');
    change({ ...design, layers: [...design.layers, { id, type, asset_id: asset,
      x: 60, y: 60, width: type === 'image' ? 720 : 360, height: type === 'image' ? 540 : 120,
      text: type === 'text' ? 'Headline' : '', color: '#253c8a', font_size: 48, font: 'sans-serif', fit: 'cover' }] });
    setSelected(id);
  }
  function reorder(step: number) {
    const index = design.layers.findIndex((item) => item.id === selected);
    const target = index + step;
    if (index < 0 || target < 0 || target >= design.layers.length) return;
    const layers = [...design.layers];
    [layers[index], layers[target]] = [layers[target], layers[index]];
    change({ ...design, layers });
  }
  async function save() {
    setBusy(true); setError('');
    try { setRevision((await saveEditor(project, design, revision)).revision); setStatus('Design saved.'); }
    catch (cause) { setError(errorMessage(cause, 'Could not save design.')); }
    finally { setBusy(false); }
  }

  if (!project) return <main className="p-6 text-gray-900"><Link className="text-indigo-700 underline" href="/dashboard">Choose a project on the dashboard</Link></main>;
  return (
    <main className="mx-auto w-full max-w-6xl p-5 text-gray-900">
      <h1 className="mb-4 text-2xl font-semibold">Design editor</h1>
      <div className="mb-4 flex flex-wrap gap-2">
        <button className={control} onClick={() => add('text')} disabled={design.layers.length >= 24}>Add text</button>
        <button className={control} onClick={() => add('shape')} disabled={design.layers.length >= 24}>Add rectangle</button>
        <label className={control}>Image layer
          <input type="file" accept="image/png,image/jpeg,image/webp" disabled={busy || design.layers.length >= 24}
            className="ml-2 w-44" onChange={async (event) => {
              const file = event.target.files?.[0];
              if (!file) return;
              setBusy(true); setError('');
              try { add('image', await uploadAsset(file)); }
              catch (cause) { setError(errorMessage(cause, 'Image could not be loaded.')); }
              finally { setBusy(false); }
            }} /></label>
        <select className={control} aria-label="Canvas size" value={Object.keys(sizes).find(
          (name) => sizes[name as keyof typeof sizes].join('x') === `${design.width}x${design.height}`) ?? ''}
          onChange={(event) => {
            const [width, height] = sizes[event.target.value as keyof typeof sizes];
            change({ ...design, width, height });
          }}>{Object.keys(sizes).map((name) => <option key={name}>{name}</option>)}</select>
        <button className={control} aria-pressed={safeZone} onClick={() => setSafeZone((value) => !value)}>Safe zone</button>
        <button className={control} disabled={!past.length} onClick={() => {
          setFuture([design, ...future]); setDesign(past[past.length - 1]); setPast(past.slice(0, -1));
        }}>Undo</button>
        <button className={control} disabled={!future.length} onClick={() => {
          setPast([...past, design]); setDesign(future[0]); setFuture(future.slice(1));
        }}>Redo</button>
        <button className={control} disabled={busy} onClick={() => void save()}>Save design</button>
        <button className={control} onClick={() => {
          if (!canvas.current) return;
          const link = document.createElement('a'); link.download = 'codai-design.png';
          link.href = canvas.current.toDataURL('image/png'); link.click();
        }}>Export PNG</button>
      </div>
      {error && <p role="alert" className="mb-2 text-red-700">{error}</p>}
      {status && <p role="status" className="mb-2 text-indigo-700">{status}</p>}
      <div className="grid items-start gap-4 md:grid-cols-[minmax(0,1fr)_15rem]">
        <div className="relative mx-auto max-w-full border border-gray-300 bg-white">
          <canvas className="block max-h-[65vh] max-w-full object-contain" ref={canvas} width={design.width} height={design.height} aria-label="Design canvas" />
          {safeZone && <div className="pointer-events-none absolute inset-x-[8%] inset-y-[12%] border-2 border-dashed border-indigo-600" />}
        </div>
        <aside className="space-y-3 rounded-lg border border-gray-200 bg-white p-3 text-sm">
          <h2 className="font-semibold">Layers</h2>
          {design.layers.map((item, index) => <button className={`block w-full rounded px-2 py-1 text-left ${selected === item.id ? 'bg-indigo-100' : ''}`}
            key={item.id} onClick={() => setSelected(item.id)}>{index + 1}. {item.type} {item.type === 'text' ? item.text.slice(0, 18) : ''}</button>)}
          {layer && <div className="grid grid-cols-2 gap-2">
            {(['x', 'y', 'width', 'height'] as const).map((name) => <label key={name} className="capitalize">{name}
              <input type="number" className="w-full rounded border p-1" min={name.length > 1 ? 1 : -4096}
                max={4096} value={layer[name]} onChange={(event) => edit({ [name]: Number(event.target.value) })} /></label>)}
            {layer.type === 'text' && <>
              <textarea aria-label="Layer text" maxLength={500} className="col-span-2 rounded border p-1" value={layer.text} onChange={(e) => edit({ text: e.target.value })} />
              <select className={control} aria-label="Font family" value={layer.font} onChange={(e) => edit({ font: e.target.value as EditorLayer['font'] })}>
                <option value="sans-serif">Sans serif</option><option value="serif">Serif</option><option value="monospace">Monospace</option>
              </select>
              <input type="number" aria-label="Font size" className="rounded border p-1" min={8} max={300} value={layer.font_size}
                onChange={(e) => edit({ font_size: Number(e.target.value) })} />
            </>}
            {layer.type === 'image' ? <select className={control} aria-label="Image crop" value={layer.fit} onChange={(e) => edit({ fit: e.target.value as EditorLayer['fit'] })}>
              <option value="cover">Crop to fill</option><option value="contain">Fit whole image</option></select>
              : <input type="color" aria-label="Layer color" value={layer.color} onChange={(e) => edit({ color: e.target.value })} />}
            <div className="col-span-2 flex flex-wrap gap-1">{colors.map((color) => <button key={color} className="h-5 w-5 rounded border"
              aria-label={`Use brand color ${color}`} style={{ backgroundColor: color }} onClick={() => edit({ color })} />)}</div>
            <button className={control} onClick={() => reorder(-1)}>Send back</button>
            <button className={control} onClick={() => reorder(1)}>Bring forward</button>
            <button className={control} onClick={() => { change({ ...design, layers: design.layers.filter((item) => item.id !== selected) }); setSelected(''); }}>
              Remove layer
            </button>
          </div>}
        </aside>
      </div>
    </main>
  );
}
