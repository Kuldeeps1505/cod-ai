import type { ReactNode } from 'react';
import AccountGate from '@/components/AccountGate';

export default function WorkspaceLayout({ children }: { children: ReactNode }) {
  return <AccountGate>{children}</AccountGate>;
}
