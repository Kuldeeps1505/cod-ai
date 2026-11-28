'use client';

import { useEffect, useState } from 'react';
import axios from 'axios';
import { useParams } from 'next/navigation';
import {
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
    <label className="block text-sm font-medium text-gray-700">
      {label}
      <select
        value={value}
        onChange={(event) => setter(Number(event.target.value))}
        className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2"
      >
        {[1, 2, 3, 4, 5].map((score) => <option key={score} value={score}>{score} / 5</option>)}
      </select>
    </label>
  );

  if (isLoading) {
    return <main className="mx-auto max-w-3xl p-8 text-gray-700">Loading private review…</main>;
  }
  if (error && !shared) {
    return <main className="mx-auto max-w-3xl p-8"><h1 className="text-2xl font-bold">Review unavailable</h1><p className="mt-3 text-red-700">{error}</p></main>;
  }
  if (!shared) return null;

  return (
    <main className="min-h-screen bg-gray-50 px-4 py-8 text-gray-900">
      <div className="mx-auto max-w-3xl space-y-6">
        <header>
          <p className="text-sm font-semibold uppercase tracking-wide text-indigo-600">Private design review</p>
          <h1 className="mt-1 text-3xl font-bold">{shared.project_title}</h1>
          <p className="mt-2 text-gray-600">
            {shared.category.replace('_', ' ')} · v{shared.version_number}: {shared.label}
          </p>
        </header>
        <img src={imageUrl} alt="Design shared for review" className="max-h-[70vh] w-full rounded-xl border border-gray-200 bg-white object-contain" />
        {shared.review && (
          <section className="space-y-4 rounded-xl border border-gray-200 bg-white p-5">
            <div>
              <h2 className="font-semibold">AI summary</h2>
              <p className="mt-1">{shared.review.summary}</p>
              <h3 className="mt-3 font-semibold">Current state</h3>
              <p className="mt-1">{shared.review.current_state}</p>
            </div>
            <div>
              <h3 className="font-semibold">Visible observations</h3>
              <ul className="mt-1 list-disc pl-5">{shared.review.visual_observations.map((item, index) => <li key={index}>{item}</li>)}</ul>
            </div>
            <div>
              <h3 className="font-semibold">AI suggestions</h3>
              <ul className="mt-1 list-disc pl-5">
                {shared.review.feedback.map((item, index) => <li key={index}><span className="font-medium capitalize">{item.priority} priority:</span> {item.suggestion} — {item.reason}</li>)}
              </ul>
            </div>
            <ul className="list-disc border-t border-gray-100 pt-3 pl-5 text-xs text-gray-600">
              {shared.review.limitations.map((item, index) => <li key={index}>{item}</li>)}
            </ul>
          </section>
        )}
        <section className="rounded-xl border border-gray-200 bg-white p-5">
          <h2 className="text-xl font-semibold">Your feedback</h2>
          {submitted ? (
            <p role="status" className="mt-3 rounded-lg bg-green-50 p-3 text-green-800">Thanks — your feedback was submitted to the project owner.</p>
          ) : (
            <form onSubmit={submit} className="mt-4 space-y-4">
              <label className="block text-sm font-medium text-gray-700">
                Name (optional)
                <input value={reviewerName} onChange={(event) => setReviewerName(event.target.value)} maxLength={80} className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2" />
              </label>
              <div className="grid gap-4 sm:grid-cols-2">
                {ratingField(shared.category === 'house_layout' ? 'Plan clarity' : 'Clarity', clarity, setClarity)}
                {ratingField(shared.category === 'house_layout' ? 'Layout usability' : 'Usability', usability, setUsability)}
                {ratingField(shared.category === 'branding' ? 'Brand/message fit' : 'Fit to requirements', requirementFit, setRequirementFit)}
                {ratingField(shared.category === 'branding' ? 'Brand visual appeal' : 'Visual appeal', visualAppeal, setVisualAppeal)}
              </div>
              <label className="block text-sm font-medium text-gray-700">
                Written feedback (optional)
                <textarea value={comment} onChange={(event) => setComment(event.target.value)} maxLength={2000} rows={4} className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2" />
              </label>
              {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
              <button type="submit" disabled={isSubmitting} className="rounded-lg bg-indigo-600 px-5 py-3 font-semibold text-white disabled:opacity-50">
                {isSubmitting ? 'Submitting…' : 'Submit feedback'}
              </button>
            </form>
          )}
          <p className="mt-4 text-xs text-gray-500">Rate each area from 1 (needs work) to 5 (excellent). Review links can be revoked by the project owner.</p>
        </section>
      </div>
    </main>
  );
}
