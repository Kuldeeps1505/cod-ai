'use client';

import { useEffect, useState } from 'react';
import { annotateVersion, decideApproval, errorMessage, getVersionCollaboration } from '@/lib/api';

export default function VersionCollaboration({ project, version, image }: { project: string; version: string; image?: string }) {
  const [data, setData] = useState<Awaited<ReturnType<typeof getVersionCollaboration>>>();
  const [point, setPoint] = useState<{ x: number; y: number }>();
  const [comment, setComment] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    getVersionCollaboration(project, version).then((value) => { if (active) setData(value); })
      .catch((err) => { if (active) setError(errorMessage(err, 'Collaboration could not be loaded.')); });
    return () => { active = false; };
  }, [project, version]);

  async function run(action: () => Promise<void>) {
    setSaving(true);
    setError('');
    try {
      await action();
      setData(await getVersionCollaboration(project, version));
    } catch (cause) {
      setError(errorMessage(cause, 'Could not save your review.'));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mt-2 space-y-2 text-xs">
      {image && (
        <button type="button" className="relative block cursor-crosshair focus-visible:ring-2" aria-label="Choose annotation position"
          onClick={(event) => {
            const bounds = event.currentTarget.getBoundingClientRect();
            setPoint({ x: event.detail ? (event.clientX - bounds.left) / bounds.width : .5,
              y: event.detail ? (event.clientY - bounds.top) / bounds.height : .5 });
          }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={image} className="max-h-52 rounded" alt="Click a position on the design to add an annotation" />
          {[...(data?.annotations ?? []), ...(point ? [{ ...point, id: 'draft' }] : [])].map((item) => (
            <span key={item.id} aria-hidden className="absolute h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-indigo-600"
              style={{ left: `${item.x * 100}%`, top: `${item.y * 100}%` }} />
          ))}
        </button>
      )}
      {point && (
        <form className="space-y-1" onSubmit={(event) => {
          event.preventDefault();
          void run(async () => {
            await annotateVersion(project, version, { ...point, comment });
            setPoint(undefined);
            setComment('');
          });
        }}>
          <label>Annotation<textarea className="w-full rounded border p-1" required maxLength={1000} value={comment}
            onChange={(event) => setComment(event.target.value)} /></label>
          <button className="text-indigo-700 underline" disabled={saving}>Save annotation</button>
        </form>
      )}
      <ul className="space-y-1">{data?.annotations.map((item) =>
        <li key={item.id}><strong>{item.display_name}</strong> {item.comment}</li>)}</ul>
      {data?.approvals.map((item, index) =>
        <p key={index}>{item.display_name} · {item.decision === 'approved' ? 'Approved' : 'Changes requested'}</p>)}
      <div className="flex flex-wrap gap-2 text-indigo-700">
        <button type="button" disabled={saving} className="underline"
          onClick={() => void run(() => decideApproval(project, version, 'approved'))}>Approve version</button>
        <button type="button" disabled={saving} className="underline"
          onClick={() => void run(() => decideApproval(project, version, 'changes_requested'))}>Request changes</button>
      </div>
      {error && <p role="alert" className="text-red-700">{error}</p>}
    </div>
  );
}
