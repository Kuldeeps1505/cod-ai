import type { DesignReview } from '@/lib/api';

export function ReviewSummary({ review }: { review: DesignReview }) {
  return <div className="stacked">
    <div><h3 className="font-semibold">Review summary</h3><p className="mt-1">{review.summary}</p><p className="meta mt-1">{review.current_state}</p></div>
    {review.visual_observations.length > 0 && <ul className="plain-list">{review.visual_observations.map((value, index) => <li key={index}>{value}</li>)}</ul>}
    {review.requirement_checks.length > 0 && <div className="surface-list">{review.requirement_checks.map((item, index) => <div key={index} className="py-2">
      <strong>{item.requirement}</strong> <span className="meta">· {item.status}</span><p>{item.notes}</p></div>)}</div>}
    <div><h3 className="font-semibold">Suggested changes</h3><ul className="plain-list">{review.feedback.map((item, index) =>
      <li key={index}><strong>{item.suggestion}</strong> <span className="meta">{item.reason}</span></li>)}</ul></div>
    {review.limitations.length > 0 && <p className="meta">{review.limitations.join(' ')}</p>}
  </div>;
}

