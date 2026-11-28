import AccountGate from '@/components/AccountGate';
import DesignEditor from '@/components/DesignEditor';

export default async function EditorPage({ searchParams }: { searchParams: Promise<{ project?: string }> }) {
  const { project } = await searchParams;
  return <AccountGate><DesignEditor project={project ?? ''} /></AccountGate>;
}
