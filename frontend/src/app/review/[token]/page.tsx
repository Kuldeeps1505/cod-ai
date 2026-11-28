'use client';

import { LockKeyhole } from 'lucide-react';
import { useParams } from 'next/navigation';
import { useCallback, useRef, useState, type FormEvent } from 'react';
import { Button, Callout, Field, Heading, Loading, Preview } from '@/components/ui';
import { ReviewSummary } from '@/features/projects/ReviewSummary';
import { useResource } from '@/hooks/useResource';
import { errorMessage, getSharedReview, reviewImageUrl, submitReviewerFeedback } from '@/lib/api';
import { categoryLabel } from '@/lib/format';

const fields = [['clarity', 'Clarity'], ['usability', 'Usability'], ['requirement_fit', 'Fit to requirements'], ['visual_appeal', 'Visual appeal']] as const;

export default function SharedReviewPage() {
  const { token } = useParams<{ token: string }>();
  const resource = useResource(token, useCallback((signal) => getSharedReview(token, signal), [token]));
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState('');
  const sending = useRef(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending.current) return;
    sending.current = true;
    setBusy(true); setError('');
    const form = new FormData(event.currentTarget);
    try {
      await submitReviewerFeedback(token, {
        reviewer_name: String(form.get('name') ?? '').trim(), comment: String(form.get('comment') ?? '').trim(),
        clarity: Number(form.get('clarity')), usability: Number(form.get('usability')),
        requirement_fit: Number(form.get('requirement_fit')), visual_appeal: Number(form.get('visual_appeal')),
      });
      setSent(true);
    } catch (cause) { setError(errorMessage(cause, 'Your feedback could not be submitted.')); }
    finally { sending.current = false; setBusy(false); }
  }
  const shared = resource.value;
  return <main className="sheet guest-review">
    <div className="inline-actions mb-6"><LockKeyhole size={15} /><span className="eyebrow">Private design review</span></div>
    {resource.loading ? <Loading label="Opening review…" /> : !shared ? <>
      <Heading title="Review unavailable" description="The link may have expired or been revoked. Ask the project owner for a new link if you still need access." />
      {resource.error && <Callout tone="error">{resource.error}</Callout>}
      <Button className="mt-4" onClick={resource.refresh}>Try again</Button>
    </> : <>
      <Heading title={shared.project_title} description={`${categoryLabel[shared.category]} · Version ${shared.version_number} · ${shared.label}`} />
      <div className="guest-layout">
        <div className="stacked">
          <Preview src={reviewImageUrl(token)} alt="Design shared for review" fit="contain" priority />
          {shared.review && <section className="guest-summary" aria-label="Design review summary"><ReviewSummary review={shared.review} /></section>}
        </div>
        <section className="guest-feedback panel"><div className="section-heading"><h2>Your feedback</h2></div>
          {sent ? <Callout>Thanks. Your feedback was submitted to the project owner.</Callout> :
            <form className="form-stack" onSubmit={submit}>
              <Field label="Name (optional)"><input className="input" name="name" maxLength={80} /></Field>
              <div className="property-grid mt-0">
                {fields.map(([key, label]) => <Field key={key} label={label}><select name={key} className="input" defaultValue={3}>
                  {[1, 2, 3, 4, 5].map((value) => <option key={value} value={value}>{value} / 5</option>)}
                </select></Field>)}
              </div>
              <Field label="Written feedback (optional)"><textarea className="input" name="comment" rows={4} maxLength={2000} /></Field>
              {error && <Callout tone="error">{error}</Callout>}
              <Button type="submit" variant="primary" disabled={busy}>{busy ? 'Submitting…' : 'Submit feedback'}</Button>
              <p className="meta">1 means needs work, and 5 means excellent.</p>
            </form>}
        </section>
      </div>
    </>}
  </main>;
}
