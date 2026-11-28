'use client';

import Link from 'next/link';
import { ArrowRight, ArrowUpRight, Images, Plus, Wand2 } from 'lucide-react';
import { useCallback } from 'react';
import { assetPage, jobsPage, listBrandKits, listProjects, recentReviewActivity, assetUrl, isTerminal } from '@/lib/api';
import { dateLabel, jobLabel } from '@/lib/format';
import { useWorkspace } from '@/components/layout/AppShell';
import { ActionLink, Button, Callout, Empty, Heading, Loading, Preview, State } from '@/components/ui';
import { useResource } from '@/hooks/useResource';
import { ProjectTile } from '@/features/projects/ProjectList';

export default function Dashboard() {
  const { selected } = useWorkspace();
  const scope = useResource('overview-projects', listProjects);
  const assets = useResource('overview-assets', useCallback((signal) => assetPage({ kind: 'image', limit: 6 }, signal), []));
  const jobs = useResource('overview-jobs', useCallback((signal) => jobsPage(undefined, signal), []));
  const reviews = useResource('overview-reviews', recentReviewActivity);
  const kits = useResource('overview-kits', listBrandKits);
  const projects = (scope.value ?? []).filter((project) => (project.workspace_id ?? '') === selected)
    .sort((a, b) => (b.updated_at ?? '').localeCompare(a.updated_at ?? ''));
  const relevant = new Set(projects.map((project) => project.id));
  const feedback = (reviews.value ?? []).filter((item) => item.project_id && relevant.has(item.project_id));
  const brandKits = (kits.value ?? []).filter((kit) => (kit.workspace_id ?? '') === selected);

  const activeJobs = (jobs.value?.items ?? []).filter((job) => !isTerminal(job));
  const jobItems = activeJobs.length ? activeJobs : (jobs.value?.items ?? []).slice(0, 3);
  return <main className="sheet overview">
    <Heading title="Workspace overview" description="Pick up a project, start a concept, or check what’s ready for review.">
      <ActionLink href="/studio"><Wand2 /> Generate design</ActionLink>
      <ActionLink variant="primary" href="/projects?create=1"><Plus /> New project</ActionLink>
    </Heading>

    <section aria-labelledby="recent-projects" className="overview-main">
      <div className="section-heading"><div><h2 id="recent-projects">Continue working</h2><p className="meta mt-1">Recent projects in this workspace</p></div>
        <Link href="/projects" className="quiet-link">All projects <ArrowRight size={15} /></Link></div>
      {scope.error ? <Callout tone="error">{scope.error} <Button onClick={scope.refresh}>Try again</Button></Callout> :
        scope.loading && !scope.value ? <Loading label="Loading projects…" /> : projects.length ? <div className="project-grid">
          {projects.slice(0, 3).map((project) => <ProjectTile key={project.id} project={project} />)}
        </div> : <Empty title="Start with a project" detail="Set up a place for your designs, then open Studio or upload your first version.">
          <ActionLink href="/projects?create=1"><Plus /> Create project</ActionLink>
        </Empty>}
    </section>

    <div className="overview-columns">
      <section aria-labelledby="overview-assets">
        <div className="section-heading"><div><h2 id="overview-assets">Recent assets</h2><p className="meta mt-1">Your saved images and concepts</p></div>
          <Link href="/assets" className="quiet-link">Asset library <ArrowRight size={15} /></Link></div>
        {assets.error ? <Callout tone="error">{assets.error}</Callout> : assets.loading && !assets.value ? <Loading label="Loading assets…" /> :
          assets.value?.items.length ? <div className="overview-assets">
            {assets.value.items.map((asset) => <Link key={asset.id} href={`/assets?asset=${asset.id}`} className="overview-asset">
              <Preview src={assetUrl(asset.id)} alt={asset.title} /><span>{asset.title}</span>
            </Link>)}
          </div> : <Empty title="No assets yet" detail="Generated designs and uploaded images will appear here."><ActionLink href="/assets"><Images /> View library</ActionLink></Empty>}
      </section>
      <aside className="overview-aside">
        <section aria-labelledby="overview-jobs">
          <div className="section-heading"><h2 id="overview-jobs">Generation jobs</h2><Link className="quiet-link" href="/jobs">View queue <ArrowUpRight size={14} /></Link></div>
          {jobs.error ? <Callout tone="error">{jobs.error}</Callout> : jobItems.length ? <ul className="surface-list">
            {jobItems.map((job) => <li className="overview-line" key={job.id}><Link href={`/jobs?job=${job.id}`}>{jobLabel[job.kind] ?? job.kind}</Link><State value={job.state} /></li>)}
          </ul> : <p className="meta">Jobs will appear here as you generate.</p>}
        </section>
        <section aria-labelledby="overview-reviews">
          <div className="section-heading"><h2 id="overview-reviews">Recent reviews</h2><Link className="quiet-link" href="/reviews">View reviews <ArrowUpRight size={14} /></Link></div>
          {reviews.error ? <Callout tone="error">{reviews.error}</Callout> : feedback.length ? <ul className="surface-list">
            {feedback.slice(0, 3).map((review) => <li className="overview-line" key={review.id}>
              <Link href={`/projects/${review.project_id}?tab=reviews`}><strong>{review.title}</strong><span className="meta block">{review.reviewer_name || 'Guest reviewer'} · v{review.version_number}</span></Link>
              <span className="meta">{dateLabel(review.created_at)}</span></li>)}
          </ul> : <p className="meta">Feedback appears here after your reviewers submit it.</p>}
        </section>
      </aside>
    </div>
    {brandKits.length > 0 && <section className="overview-kits">
      <div className="section-heading"><h2>Brand kits</h2><Link href="/brand-kits" className="quiet-link">Manage kits <ArrowRight size={15} /></Link></div>
      <div className="inline-actions">{brandKits.slice(0, 6).map((kit) => <Link className="control" href="/brand-kits" key={kit.id}>
        <span className="swatch-stack" aria-hidden="true">{kit.palette.slice(0, 3).map((color, index) => <i key={index} style={{ backgroundColor: color }} />)}</span>{kit.name}</Link>)}</div>
    </section>}
  </main>;
}
