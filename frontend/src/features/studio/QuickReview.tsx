'use client';

import { useState, type FormEvent } from 'react';
import { Button, Callout, Field, Preview } from '@/components/ui';
import { ReviewSummary } from '@/features/projects/ReviewSummary';
import { assetUrl, errorMessage, reviewImageAsset, reviewUploadedDesign, type DesignCategory, type DesignReviewResponse } from '@/lib/api';
import { categoryLabel } from '@/lib/format';

export default function QuickReview({ asset }: { asset?: string }) {
  const [review, setReview] = useState<DesignReviewResponse>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const file = form.get('file');
    if (!asset && (!(file instanceof File) || !file.size || file.size > 10 * 1024 * 1024)) {
      setError('Choose a PNG, JPEG, or WebP image up to 10 MB.');
      return;
    }
    setBusy(true); setError('');
    try {
      setReview(asset ? await reviewImageAsset(asset) : await reviewUploadedDesign(
        file as File, String(form.get('category')) as DesignCategory, String(form.get('brief')),
      ));
    } catch (cause) { setError(errorMessage(cause, 'The design could not be reviewed.')); }
    finally { setBusy(false); }
  }

  return <div className="stacked">
    {!review && <form className="form-stack" onSubmit={submit}>
      {!asset && <>
        <Field label="Image file"><input className="input" name="file" type="file" accept="image/png,image/jpeg,image/webp" required /></Field>
        <Field label="Category"><select className="input" name="category">
          {Object.entries(categoryLabel).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select></Field>
        <Field label="What should the review consider?"><textarea className="input" name="brief" rows={3} maxLength={5000} /></Field>
      </>}
      {error && <Callout tone="error">{error}</Callout>}
      <Button type="submit" variant="primary" disabled={busy}>{busy ? 'Reviewing…' : 'Review image'}</Button>
    </form>}
    {review && <>
      {!asset && <Preview src={assetUrl(review.design_id)} alt="Reviewed design" fit="contain" />}
      <ReviewSummary review={review.review} />
    </>}
  </div>;
}
