'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { useWorkspace } from '@/components/layout/AppShell';
import { useTheme, type Theme } from '@/components/layout/Theme';
import { Button, Callout, Field, Heading } from '@/components/ui';
import { addWorkspaceMember, disconnectDrive, errorMessage, getDriveAuthUrl, getDriveStatus, newWorkspace, updateAccount } from '@/lib/api';

export default function SettingsPage() {
  const workspace = useWorkspace();
  const { theme, setTheme } = useTheme();
  const [drive, setDrive] = useState<boolean>();
  const [issue, setIssue] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const selected = workspace.workspaces.find((item) => item.id === workspace.selected);
  useEffect(() => {
    let active = true;
    getDriveStatus().then((result) => { if (active) setDrive(result.authorized); }).catch(() => {});
    return () => { active = false; };
  }, []);
  async function run(task: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setIssue(''); setNotice('');
    try { await task(); }
    catch (cause) { setIssue(errorMessage(cause, 'The setting could not be updated.')); }
    finally { setBusy(false); }
  }
  function profile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get('name')).trim();
    void run(async () => { workspace.updateAccount(await updateAccount(value)); setNotice('Profile updated.'); });
  }
  return <main className="sheet"><Heading title="Settings" description="Manage your profile, appearance, and workspace connections." />
    {issue && <Callout tone="error">{issue}</Callout>}{notice && <p role="status" className="meta">{notice}</p>}
    <div className="settings-list">
      <section><h2>Profile</h2><form className="form-stack" onSubmit={profile}>
        <Field label="Display name"><input className="input" name="name" defaultValue={workspace.account.display_name} maxLength={120} required /></Field>
        <p className="meta">{workspace.account.email}</p><Button type="submit" variant="primary" disabled={busy}>Save profile</Button>
      </form></section>
      <section><h2>Appearance</h2><div className="inline-actions">
        {(['system', 'light', 'dark'] as Theme[]).map((mode) => <Button key={mode} aria-pressed={theme === mode}
          variant={theme === mode ? 'primary' : 'secondary'} onClick={() => setTheme(mode)}>{mode[0].toUpperCase() + mode.slice(1)}</Button>)}
      </div></section>
      <section><h2>Workspaces</h2><form className="form-stack" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const name = String(new FormData(form).get('name')).trim();
        void run(async () => { await newWorkspace(name); form.reset(); workspace.refresh(); setNotice('Workspace created. Switch to it from the navigation.'); });
      }}>
        <Field label="Workspace name"><input className="input" name="name" required maxLength={120} /></Field>
        <Button type="submit" disabled={busy}>Create workspace</Button>
      </form></section>
      {selected && ['owner', 'administrator'].includes(selected.role) && <section><h2>Access for {selected.name}</h2>
        <form className="form-stack" onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget; const data = new FormData(form);
          void run(async () => { await addWorkspaceMember(selected.id, String(data.get('email')), String(data.get('role'))); form.reset(); setNotice('Member access updated.'); });
        }}><Field label="Account email"><input className="input" name="email" type="email" required maxLength={254} /></Field>
          <Field label="Role"><select className="input" name="role"><option value="viewer">Viewer</option><option value="reviewer">Reviewer</option>
            <option value="editor">Editor</option>{selected.role === 'owner' && <option value="administrator">Administrator</option>}</select></Field>
          <Button type="submit" disabled={busy}>Update access</Button>
        </form></section>}
      <section><h2>Google Drive</h2>
        <p className="meta mb-2">{drive === undefined ? 'Connection status unavailable' : drive ? 'Connected to your account' : 'Not connected'}</p>
        <Button disabled={busy} onClick={() => void run(async () => {
          if (drive) { await disconnectDrive(); setDrive(false); setNotice('Google Drive disconnected.'); }
          else window.location.assign((await getDriveAuthUrl()).auth_url);
        })}>{drive ? 'Disconnect Drive' : 'Connect Drive'}</Button>
      </section>
    </div>
  </main>;
}
