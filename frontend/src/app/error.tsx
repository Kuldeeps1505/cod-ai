'use client';

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return <main className="mx-auto max-w-md p-8 text-gray-900">
    <h1 className="text-xl font-semibold">This page could not be displayed.</h1>
    <button className="mt-5 rounded-md bg-indigo-700 px-4 py-2 text-white" onClick={reset}>Try again</button>
  </main>;
}
