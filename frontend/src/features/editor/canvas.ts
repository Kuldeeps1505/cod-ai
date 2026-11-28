import { assetUrl, type EditorDocument, type EditorLayer } from '@/lib/api';

const images = new Map<string, Promise<HTMLImageElement>>();
export function clearCanvasCache() { images.clear(); }

function getImage(id: string) {
  const previous = images.get(id);
  if (previous) return previous;
  const pending = new Promise<HTMLImageElement>((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => { images.delete(id); reject(new Error('An image layer could not be loaded. Open its asset or replace the layer.')); };
    image.crossOrigin = 'use-credentials';
    image.src = assetUrl(id);
  });
  if (images.size >= 18) images.delete(images.keys().next().value ?? '');
  images.set(id, pending);
  return pending;
}

export async function paint(canvas: HTMLCanvasElement, design: EditorDocument, cancelled: () => boolean) {
  const layers = await Promise.all(design.layers.filter((layer) => !layer.hidden).map(async (layer) =>
    ({ layer, image: layer.asset_id ? await getImage(layer.asset_id).catch(() => undefined) : undefined })));
  if (cancelled()) return false;
  const context = canvas.getContext('2d');
  if (!context) return false;
  context.fillStyle = '#ffffff';
  context.fillRect(0, 0, design.width, design.height);
  for (const { layer, image } of layers) {
    const { x, y, width, height } = layer;
    context.save();
    context.globalAlpha = layer.opacity ?? 1;
    context.translate(x + width / 2, y + height / 2);
    context.rotate((layer.rotation ?? 0) * Math.PI / 180);
    context.translate(-width / 2, -height / 2);
    context.beginPath();
    context.rect(0, 0, width, height);
    context.clip();
    context.fillStyle = layer.color;
    if (image) {
      const fit = layer.fit === 'cover' ? Math.max : Math.min;
      const scale = fit(width / image.naturalWidth, height / image.naturalHeight);
      const w = image.naturalWidth * scale;
      const h = image.naturalHeight * scale;
      context.drawImage(image, (width - w) / 2, (height - h) / 2, w, h);
    } else if (layer.type === 'text') {
      context.font = `${layer.font_size}px ${layer.font}`;
      context.textBaseline = 'top';
      layer.text.split('\n').forEach((line, index) => context.fillText(line, 0, index * layer.font_size * 1.2, width));
    } else if (layer.type === 'shape') context.fillRect(0, 0, width, height);
    context.restore();
  }
  return layers.some(({ layer, image }) => layer.type === 'image' && !image);
}

export function makeLayer(type: EditorLayer['type'], asset: string | null = null): EditorLayer {
  return {
    id: crypto.randomUUID().replace(/-/g, ''), type, asset_id: asset, x: 60, y: 60,
    width: type === 'image' ? 750 : 430, height: type === 'image' ? 580 : 140,
    text: type === 'text' ? 'Headline' : '', color: '#265540', font_size: 60, font: 'sans-serif',
    fit: 'cover', rotation: 0, opacity: 1, hidden: false, locked: false,
  };
}
