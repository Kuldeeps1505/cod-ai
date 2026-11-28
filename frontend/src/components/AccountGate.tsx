'use client';

import { Eye, EyeOff } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import AppShell, { ProductBrand } from './layout/AppShell';
import { ApiIssue, errorMessage, getAccount, register, signIn, signOut, type Account } from '@/lib/api';
import { Button, Callout, Field, Heading, IconButton, Loading } from '@/components/ui';

function clearPrivateBrowserState() {
  try {
    for (let index = sessionStorage.length - 1; index >= 0; index--) {
      const key = sessionStorage.key(index);
      if (key?.startsWith('codai_draft_') || key?.startsWith('codai_workspace_')) sessionStorage.removeItem(key);
    }
  } catch { /* Browser storage may be unavailable. */ }
}

export default function AccountGate({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null);
  const [probe, setProbe] = useState(0);
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState('');
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState('');
  const pending = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    const expire = () => {
      clearPrivateBrowserState();
      setAccount(null); setCreating(false); setVisible(false); setError('Your session ended. Sign in to continue.');
    };
    window.addEventListener('codai:session-expired', expire);
    getAccount(controller.signal).then((value) => { if (!controller.signal.aborted) setAccount(value); })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted && (!(cause instanceof ApiIssue) || cause.status !== 401)) {
          setUnavailable(errorMessage(cause, 'The workspace could not be reached.'));
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => { controller.abort(); window.removeEventListener('codai:session-expired', expire); };
  }, [probe]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    pending.current = true;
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
      pending.current = false;
      setBusy(false);
    }
  }

  async function logout() {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError('');
    try {
      await signOut();
      clearPrivateBrowserState();
      setAccount(null);
      setCreating(false);
      setVisible(false);
    } catch (cause) {
      if (cause instanceof ApiIssue && cause.status === 401) {
        clearPrivateBrowserState();
        setAccount(null); setCreating(false); setVisible(false);
      }
      else setError(errorMessage(cause, 'Could not sign out. Try again.'));
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  if (account) return <AppShell key={account.id} account={account} updateAccount={setAccount} logout={() => void logout()} busy={busy}>
    {error && <div className="workspace-notice"><Callout tone="error">{error}</Callout></div>}
    {children}
  </AppShell>;

  return <div className="auth">
    <aside className="auth-aside">
      <ProductBrand />
      <div><h2>A workspace for design and review.</h2><p>Generate concepts, refine designs, and keep feedback with the project.</p></div>
      <p className="meta">Your projects and assets stay private to your workspace.</p>
    </aside>
    <main className="auth-main">
      <div className="auth-mobile-brand"><ProductBrand /></div>
      {loading ? <Loading label="Checking your session…" /> : unavailable ? <>
        <Heading title="Workspace unavailable" />
        <Callout tone="error">{unavailable}</Callout>
        <Button className="mt-4" onClick={() => { setUnavailable(''); setLoading(true); setProbe((value) => value + 1); }}>Try again</Button>
      </> : <>
        <Heading title={creating ? 'Create a CoD AI account' : 'Sign in to CoD AI'} description={creating ? 'Start a workspace for your projects.' : 'Continue to your workspace.'} />
        <form onSubmit={submit} className="form-stack">
          {creating && <Field label="Name"><input className="input" name="name" autoComplete="name" maxLength={120} required /></Field>}
          <Field label="Email"><input className="input" name="email" type="email" autoComplete="email" maxLength={254} required /></Field>
          <div className="field"><label htmlFor="account-password">Password</label><div className="auth-password">
            <input id="account-password" className="input" name="password" type={visible ? 'text' : 'password'}
              autoComplete={creating ? 'new-password' : 'current-password'} minLength={creating ? 12 : 1} maxLength={256}
              aria-describedby={creating ? 'password-hint' : undefined} required />
            <IconButton label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible(!visible)}>{visible ? <EyeOff /> : <Eye />}</IconButton>
          </div>{creating && <p className="meta" id="password-hint">Use at least 12 characters.</p>}</div>
          {error && <Callout tone="error">{error}</Callout>}
          <Button type="submit" variant="primary" disabled={busy}>{busy ? 'Please wait…' : creating ? 'Create account' : 'Sign in'}</Button>
        </form>
        <Button className="mt-3 justify-self-start" variant="ghost" disabled={busy}
          onClick={() => { setCreating((value) => !value); setVisible(false); setError(''); }}>
          {creating ? 'Already have an account? Sign in' : 'Create an account'}
        </Button>
      </>}
    </main>
  </div>;
}
