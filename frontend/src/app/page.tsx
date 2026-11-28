import { redirect } from 'next/navigation';

export default async function Home({ searchParams }: { searchParams: Promise<{ project?: string; drive_connected?: string }> }) {
  const { project, drive_connected } = await searchParams;
  if (drive_connected === 'true') redirect('/settings?drive=connected');
  if (project && /^[0-9a-f]{32}$/.test(project)) redirect(`/projects/${project}`);
  redirect('/dashboard');
}
