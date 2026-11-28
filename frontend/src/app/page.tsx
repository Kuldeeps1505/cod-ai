import AccountGate from '@/components/AccountGate';
import Chat from '@/components/Chat';

export default function Home() {
  return (
    <main className="min-h-screen bg-gray-50">
      <AccountGate><Chat /></AccountGate>
    </main>
  );
}
