'use client';

import { useEffect, useState } from 'react';
import axios from 'axios';
import { useParams } from 'next/navigation';
import { CheckCircle2, ClipboardList, LoaderCircle, LockKeyhole, Sparkles } from 'lucide-react';
import {
  assetSourceLabel,
  getSharedReview,
  getSharedReviewImage,
  SharedReview,
  submitReviewerFeedback,
} from '@/lib/api';

export default function SharedReviewPage() {
  const params = useParams<{ token: string }>();
  const token = params.token;
  const [shared, setShared] = useState<SharedReview | null>(null);
  const [imageUrl, setImageUrl] = useState('');
  const [reviewerName, setReviewerName] = useState('');
  const [clarity, setClarity] = useState(3);
  const [usability, setUsability] = useState(3);
  const [requirementFit, setRequirementFit] = useState(3);
  const [visualAppeal, setVisualAppeal] = useState(3);
  const [comment, setComment] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    let createdUrl = '';
    const load = async () => {
      try {
        const [reviewData, imageBlob] = await Promise.all([
          getSharedReview(token),
          getSharedReviewImage(token),
        ]);
        createdUrl = URL.createObjectURL(imageBlob);
        if (!cancelled) {
          setShared(reviewData);
          setImageUrl(createdUrl);
        } else {
          URL.revokeObjectURL(createdUrl);
        }
      } catch (loadError) {
        if (!cancelled) {
          const message = axios.isAxiosError<{ detail?: string }>(loadError)
            ? loadError.response?.data?.detail || loadError.message
            : loadError instanceof Error ? loadError.message : 'Review link could not be loaded.';
          setError(message);
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    };
    void load();
    return () => {
      cancelled = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [token]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (isSubmitting) return;
    setIsSubmitting(true);
    setError('');
    try {
      await submitReviewerFeedback(token, {
        reviewer_name: reviewerName.trim(),
        clarity,
        usability,
        requirement_fit: requirementFit,
        visual_appeal: visualAppeal,
        comment: comment.trim(),
      });
      setSubmitted(true);
    } catch (submitError) {
      const message = axios.isAxiosError<{ detail?: string }>(submitError)
        ? submitError.response?.data?.detail || submitError.message
        : submitError instanceof Error ? submitError.message : 'Feedback could not be submitted.';
      setError(message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const ratingField = (
    label: string,
    value: number,
    setter: (value: number) => void
  ) => (
    <fieldset className="rating-field">
      <legend>{label}</legend>
      <div className="rating-options">
        {[1, 2, 3, 4, 5].map((score) => (
          <label key={score}>
            <input
              className="sr-only"
              type="radio"
              name={label}
              value={score}
              checked={value === score}
              onChange={() => setter(score)}
            />
            <span>{score}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );

  return (
    <div className="shared-review">
      <header className="shared-topbar">
        <div className="studio-brand">
          <span className="brand-mark"><Sparkles size={22} aria-hidden="true" /></span>
          <span><strong>CoD AI</strong><small>Design Studio</small></span>
        </div>
        <div className="review-private"><LockKeyhole size={15} aria-hidden="true" /> Private design review</div>
      </header>
      <main className="review-main">
        {isLoading ? (
          <div className="review-card review-state" role="status">
            <span className="studio-icon"><LoaderCircle size={22} aria-hidden="true" /></span>
            <p>Loading design review…</p>
          </div>
        ) : !shared ? (
          <div className="review-card review-state">
            <span className="studio-icon"><LockKeyhole size={22} aria-hidden="true" /></span>
            <h1>Review unavailable</h1>
            {error && <p role="alert">{error}</p>}
          </div>
        ) : (
          <>
            <header className="review-heading">
              <h1>{shared.project_title}</h1>
              <p><span>{shared.category.replaceAll('_', ' ')}</span><span aria-hidden="true">·</span> Version {shared.version_number} · {shared.label}{shared.generation && ` · ${assetSourceLabel(shared.generation.source)}`}</p>
            </header>
            <div className="review-grid">
              <figure className="review-card review-preview">
                <img src={imageUrl} alt={`${shared.project_title}, version ${shared.version_number}`} />
              </figure>
              <section className="review-card review-feedback" aria-labelledby="feedback-heading">
                <div className="review-card-heading">
                  <span className="studio-icon"><ClipboardList size={20} aria-hidden="true" /></span>
                  <h2 id="feedback-heading">Your feedback</h2>
                </div>
                {submitted ? (
                  <div role="status" className="review-success">
                    <CheckCircle2 size={20} aria-hidden="true" />
                    <p>Your feedback was sent to the project owner.</p>
                  </div>
                ) : (
                  <form onSubmit={submit} className="review-form">
                    <p className="review-help">Rate each area from 1 (needs work) to 5 (excellent).</p>
                    <div className="review-ratings">
                      {ratingField(shared.category === 'house_layout' ? 'Plan clarity' : 'Clarity', clarity, setClarity)}
                      {ratingField(shared.category === 'house_layout' ? 'Layout usability' : 'Usability', usability, setUsability)}
                      {ratingField(shared.category === 'branding' ? 'Brand/message fit' : 'Fit to requirements', requirementFit, setRequirementFit)}
                      {ratingField(shared.category === 'branding' ? 'Brand visual appeal' : 'Visual appeal', visualAppeal, setVisualAppeal)}
                    </div>
                    <label className="review-field">
                      Name <small>(optional)</small>
                      <input value={reviewerName} onChange={(event) => setReviewerName(event.target.value)} maxLength={80} />
                    </label>
                    <label className="review-field">
                      Written feedback <small>(optional)</small>
                      <textarea value={comment} onChange={(event) => setComment(event.target.value)} maxLength={2000} rows={4} />
                    </label>
                    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
                    <button type="submit" disabled={isSubmitting} className="studio-button studio-button-primary">
                      {isSubmitting ? 'Submitting…' : 'Submit feedback'}
                    </button>
                  </form>
                )}
              </section>
              {shared.review && (
                <section className="review-card review-ai" aria-labelledby="ai-heading">
                  <div className="review-card-heading">
                    <span className="studio-icon"><Sparkles size={20} aria-hidden="true" /></span>
                    <h2 id="ai-heading">AI summary</h2>
                  </div>
                  <p>{shared.review.summary}</p>
                  <h3>Current state</h3>
                  <p>{shared.review.current_state}</p>
                  {!!shared.review.visual_observations.length && (
                    <>
                      <h3>Visible observations</h3>
                      <ul>{shared.review.visual_observations.map((item, index) => <li key={index}>{item}</li>)}</ul>
                    </>
                  )}
                  {!!shared.review.feedback.length && (
                    <>
                      <h3>AI suggestions</h3>
                      <ul>{shared.review.feedback.map((item, index) => <li key={index}><strong>{item.priority} priority</strong> · {item.suggestion} — {item.reason}</li>)}</ul>
                    </>
                  )}
                  {!!shared.review.limitations.length && (
                    <>
                      <h3>Limitations</h3>
                      <ul>{shared.review.limitations.map((item, index) => <li key={index}>{item}</li>)}</ul>
                    </>
                  )}
                </section>
              )}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
