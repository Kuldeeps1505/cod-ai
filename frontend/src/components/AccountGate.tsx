'use client';

import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import JobHistory from './JobHistory';
import Link from 'next/link';
import { errorMessage, getAccount, register, signIn, signOut, type Account } from '@/lib/api';

export default function AccountGate({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const expire = () => setAccount(null);
    window.addEventListener('codai:session-expired', expire);
    getAccount().then((value) => { if (active) setAccount(value); })
      .catch(() => {})
      .finally(() => { if (active) setLoading(false); });
    return () => {
      active = false;
      window.removeEventListener('codai:session-expired', expire);
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError('');
    const form = new FormData(event.currentTarget);
    const email = String(form.get('email') ?? '');
    const password = String(form.get('password') ?? '');
    try {
      setAccount(creating ? await register(email, password, String(form.get('name') ?? '')) : await signIn(email, password));
    } catch (cause) {
      setError(errorMessage(cause, 'Could not sign in.'));
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    setBusy(true);
    setError('');
    try {
      await signOut();
      setAccount(null);
    } catch (cause) {
      setError(errorMessage(cause, 'Could not sign out.'));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <p className="p-6" role="status">Checking session…</p>;
  if (account) {
    return (
      <>
        <header className="flex items-center justify-end gap-3 border-b border-gray-200 bg-white px-5 py-2 text-sm">
          {error && <p role="alert" className="text-red-700">{error}</p>}
          <span className="text-gray-700">{account.display_name}</span>
          <Link href="/dashboard" className="text-indigo-700 underline">Dashboard</Link>
          <JobHistory />
          <button className="rounded-md border border-gray-300 px-3 py-1 text-gray-900 disabled:opacity-50"
            type="button" disabled={busy} onClick={() => void logout()}>Sign out</button>
        </header>
        {children}
      </>
    );
  }

  const input = 'mt-1 w-full rounded-md border border-gray-300 p-2 text-gray-950';
  return (
    <div className="mx-auto mt-[12vh] w-[min(90%,25rem)] rounded-xl border border-gray-200 bg-white p-6 text-gray-900 shadow-sm">
      <h1 className="mb-5 text-2xl font-semibold">{creating ? 'Create a CoD AI account' : 'Sign in to CoD AI'}</h1>
      <form onSubmit={submit} className="space-y-4">
        {creating && <label className="block">Name<input className={input} name="name" autoComplete="name" maxLength={120} required /></label>}
        <label className="block">Email<input className={input} name="email" type="email" autoComplete="email" maxLength={254} required /></label>
        <label className="block">Password<input className={input} name="password" type="password"
          autoComplete={creating ? 'new-password' : 'current-password'} minLength={creating ? 12 : 1} maxLength={256} required /></label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <button className="w-full rounded-md bg-indigo-600 p-2 font-semibold text-white disabled:opacity-50"
          type="submit" disabled={busy}>{busy ? 'Working…' : creating ? 'Create account' : 'Sign in'}</button>
      </form>
      <button className="mt-4 text-sm text-indigo-700 underline" type="button"
        onClick={() => { setCreating((value) => !value); setError(''); }}>
        {creating ? 'Already have an account? Sign in' : 'Create an account'}
      </button>
    </div>
  );
}
