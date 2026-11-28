'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import {
  assetUrl, createBrandKit, errorMessage, listAssets, listBrandKits, listJobs, listProjects, recentReviewActivity,
  type BrandKit, type GalleryAsset, type Job, type ProjectAccess, type ReviewActivity,
} from '@/lib/api';

export default function Dashboard() {
  const [projects, setProjects] = useState<ProjectAccess[]>([]);
  const [assets, setAssets] = useState<GalleryAsset[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [reviews, setReviews] = useState<ReviewActivity[]>([]);
  const [kits, setKits] = useState<BrandKit[]>([]);
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [sort, setSort] = useState('recent');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([listProjects(), listAssets(), listJobs(), recentReviewActivity(), listBrandKits()])
      .then(([projectList, assetList, jobList, reviewList, brandList]) => {
        if (!active) return;
        setProjects(projectList); setAssets(assetList); setJobs(jobList); setReviews(reviewList); setKits(brandList);
      })
      .catch((cause) => { if (active) setError(errorMessage(cause, 'Dashboard could not be loaded.')); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const filtered = projects.filter((project) =>
    project.title.toLowerCase().includes(query.toLowerCase()) && (!category || project.category === category))
    .sort((a, b) => sort === 'name' ? a.title.localeCompare(b.title)
      : (b.updated_at ?? '').localeCompare(a.updated_at ?? ''));
  const activeCount = jobs.filter((job) => ['PENDING', 'QUEUED', 'PROCESSING', 'RETRYING'].includes(job.state)).length;
  const field = 'rounded-lg border border-gray-300 px-3 py-2';

  return (
    <main className="mx-auto w-full max-w-6xl space-y-8 px-5 py-7 text-gray-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Workspace dashboard</h1>
        <Link className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-semibold text-white" href="/">Open studio</Link>
      </div>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {loading && <p role="status">Loading your work…</p>}
      <div className="grid gap-5 md:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
          <h2 className="text-lg font-semibold">Projects</h2>
          <div className="flex flex-wrap gap-2 text-sm">
            <input className={field} aria-label="Search projects" placeholder="Search projects" value={query} onChange={(e) => setQuery(e.target.value)} />
            <select className={field} aria-label="Filter category" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">All categories</option><option value="general">General</option><option value="branding">Branding</option>
              <option value="graphic_design">Graphic design</option><option value="house_layout">House layout</option>
            </select>
            <select className={field} aria-label="Sort projects" value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="recent">Recently updated</option><option value="name">Name</option>
            </select>
          </div>
          <ul className="divide-y divide-gray-100">{filtered.slice(0, 12).map((project) => (
            <li key={project.id} className="flex items-center justify-between py-2">
              <Link href={`/?project=${project.id}`} className="font-medium text-indigo-700">{project.title}</Link>
              {!project.workspace_id && <Link href={`/editor?project=${project.id}`} className="text-sm text-indigo-700 underline">Edit design</Link>}
            </li>
          ))}</ul>
          {!loading && filtered.length === 0 && <p className="text-sm text-gray-600">No projects match.</p>}
        </section>
        <section className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
          <h2 className="text-lg font-semibold">Generation history</h2>
          <p className="text-sm text-gray-600">{activeCount} active jobs · {jobs.filter((job) => job.state === 'COMPLETED').length} completed in the latest {jobs.length}</p>
          <ul className="divide-y divide-gray-100">{jobs.slice(0, 8).map((job) => (
            <li key={job.id} className="flex justify-between py-2 text-sm">
              <span className="capitalize">{job.kind.replace(/_/g, ' ')}</span><span className="text-gray-600">{job.state.toLowerCase()}</span>
            </li>
          ))}</ul>
        </section>
      </div>
      <section>
        <h2 className="mb-3 text-lg font-semibold">Design gallery</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5">
          {assets.filter((asset) => asset.mime_type.startsWith('image/')).slice(0, 15).map((asset) => (
            <a href={assetUrl(asset.id, true)} key={asset.id} aria-label="Download design" className="block overflow-hidden rounded-xl border border-gray-200">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img className="aspect-square w-full object-cover" src={assetUrl(asset.id)} alt="Saved design" loading="lazy" />
            </a>
          ))}
        </div>
        {!loading && assets.length === 0 && <p className="text-sm text-gray-600">Generated designs will appear here.</p>}
      </section>
      <div className="grid gap-5 md:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
          <h2 className="text-lg font-semibold">Brand kits</h2>
          <ul className="space-y-2">{kits.map((kit) =>
            <li key={kit.id} className="flex flex-wrap items-center gap-2 text-sm"><strong>{kit.name}</strong>
              {kit.palette.map((color, index) => <span aria-label={color} title={color} key={index}
                className="h-4 w-4 rounded border border-gray-300" style={{ backgroundColor: color }} />)}
            </li>)}</ul>
          <form className="grid gap-2 text-sm" onSubmit={async (event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const values = new FormData(form);
            setSaving(true); setError('');
            try {
              const kit = await createBrandKit({ name: String(values.get('name') ?? ''),
                palette: String(values.get('palette') ?? '').split(',').map((value) => value.trim()).filter(Boolean),
                typography: String(values.get('typography') ?? ''), guidelines: String(values.get('guidelines') ?? ''), audience: '' });
              setKits((existing) => [...existing, kit]); form.reset();
            } catch (cause) { setError(errorMessage(cause, 'Could not save brand kit.')); }
            finally { setSaving(false); }
          }}>
            <input className={field} name="name" placeholder="Brand name" aria-label="Brand name" required maxLength={120} />
            <input className={field} name="palette" placeholder="#253c8a, #d9e5fb" aria-label="Brand colors in hex" />
            <input className={field} name="typography" placeholder="Typography" aria-label="Typography" maxLength={500} />
            <textarea className={field} name="guidelines" placeholder="Brand guidelines" aria-label="Brand guidelines" maxLength={2000} />
            <button disabled={saving} className="justify-self-start rounded bg-indigo-700 px-3 py-1.5 text-white">Save brand kit</button>
          </form>
        </section>
        <section className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
          <h2 className="text-lg font-semibold">Review activity</h2>
          <ul className="divide-y divide-gray-100">{reviews.map((review) =>
            <li key={review.id} className="py-2 text-sm">{review.reviewer_name || 'A reviewer'} reviewed {review.title} · v{review.version_number}</li>)}</ul>
          {!loading && reviews.length === 0 && <p className="text-sm text-gray-600">No recent reviewer feedback.</p>}
        </section>
      </div>
    </main>
  );
}
