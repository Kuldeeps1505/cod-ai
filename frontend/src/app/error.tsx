'use client';

import { ActionLink, Button, Callout, Heading } from '@/components/ui';

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return <main className="sheet">
    <Heading title="This page could not be displayed." />
    <Callout tone="error">Try opening the page again. If it still fails, return to your workspace overview.</Callout>
    <div className="inline-actions mt-4"><Button variant="primary" onClick={reset}>Try again</Button><ActionLink href="/dashboard">Workspace overview</ActionLink></div>
  </main>;
}
