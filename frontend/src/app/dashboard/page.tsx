import AccountGate from '@/components/AccountGate';
import Dashboard from '@/components/Dashboard';

export default function DashboardPage() {
  return <AccountGate><Dashboard /></AccountGate>;
}
