import DesignEditor from '@/components/DesignEditor';

export const metadata = { title: 'Design Editor' };
export default async function EditorPage({ searchParams }: { searchParams: Promise<{ project?: string; asset?: string }> }) {
  const { project, asset } = await searchParams;
  return <DesignEditor key={`${project ?? ''}:${asset ?? ''}`} project={project ?? ''} asset={asset} />;
}
