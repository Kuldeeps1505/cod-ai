'use client';

import { useCallback, useState } from 'react';
import { Button, Callout, Field, Loading } from '@/components/ui';
import { useResource } from '@/hooks/useResource';
import { annotateVersion, decideApproval, errorMessage, getVersionCollaboration } from '@/lib/api';

export default function VersionCollaboration({ project, version, image }: { project: string; version: string; image: string }) {
  const resource = useResource(version, useCallback((signal) => getVersionCollaboration(project, version, signal), [project, version]));
  const [point, setPoint] = useState<{ x: number; y: number }>();
  const [comment, setComment] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [missing, setMissing] = useState(false);

  async function run(action: () => Promise<void>) {
    if (saving) return;
    setSaving(true); setError('');
    try { await action(); resource.refresh(); }
    catch (cause) { setError(errorMessage(cause, 'Could not save your review.')); }
    finally { setSaving(false); }
  }

  return <section className="stacked" aria-label="Design annotations and approvals">
    {missing ? <Callout tone="warning">This version image is unavailable.</Callout> :
      <button type="button" className="annotated-art" aria-label="Choose annotation position"
        onClick={(event) => {
          const bounds = event.currentTarget.getBoundingClientRect();
          setPoint({ x: event.detail ? (event.clientX - bounds.left) / bounds.width : .5,
            y: event.detail ? (event.clientY - bounds.top) / bounds.height : .5 });
        }}>
        {/* The image's natural aspect ratio gives annotation markers the same coordinate space as clicks. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={image} onError={() => setMissing(true)} className="annotated-image" alt="Design version with annotation markers" />
        {[...(resource.value?.annotations ?? []), ...(point ? [{ ...point, id: 'draft' }] : [])].map((item) =>
          <span key={item.id} aria-hidden="true" className="annotation-marker" style={{ left: `${item.x * 100}%`, top: `${item.y * 100}%` }} />)}
      </button>}
    {point && <form className="form-stack" onSubmit={(event) => {
      event.preventDefault();
      void run(async () => { await annotateVersion(project, version, { ...point, comment }); setPoint(undefined); setComment(''); });
    }}>
      <div className="property-grid">
        <Field label="Horizontal position (%)"><input className="input" type="number" min="0" max="100"
          value={Math.round(point.x * 100)} onChange={(event) => setPoint({ ...point, x: Math.min(100, Math.max(0, Number(event.target.value))) / 100 })} /></Field>
        <Field label="Vertical position (%)"><input className="input" type="number" min="0" max="100"
          value={Math.round(point.y * 100)} onChange={(event) => setPoint({ ...point, y: Math.min(100, Math.max(0, Number(event.target.value))) / 100 })} /></Field>
      </div>
      <Field label="Annotation"><textarea className="input" required rows={3} maxLength={1000} value={comment} onChange={(event) => setComment(event.target.value)} /></Field>
      <div className="inline-actions"><Button type="submit" variant="primary" disabled={saving}>Save annotation</Button>
        <Button onClick={() => setPoint(undefined)}>Cancel</Button></div>
    </form>}
    {resource.error && <Callout tone="error">{resource.error} <Button onClick={resource.refresh}>Try again</Button></Callout>}
    {resource.loading && !resource.value && <Loading label="Loading annotations…" />}
    {!!resource.value?.annotations.length && <ul className="surface-list">{resource.value.annotations.map((item) =>
      <li key={item.id} className="py-2"><strong>{item.display_name}</strong><p>{item.comment}</p></li>)}</ul>}
    {resource.value?.approvals.map((item, index) =>
      <p key={index} className="meta">{item.display_name} · {item.decision === 'approved' ? 'Approved' : 'Changes requested'}</p>)}
    <div className="inline-actions">
      <Button disabled={saving} onClick={() => void run(() => decideApproval(project, version, 'approved'))}>Approve version</Button>
      <Button disabled={saving} onClick={() => void run(() => decideApproval(project, version, 'changes_requested'))}>Request changes</Button>
    </div>
    {error && <Callout tone="error">{error}</Callout>}
  </section>;
}
