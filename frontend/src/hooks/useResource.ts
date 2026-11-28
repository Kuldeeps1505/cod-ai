'use client';

import { useCallback, useEffect, useState } from 'react';
import { errorMessage } from '@/lib/api';

export function useResource<T>(key: string, loader: (signal: AbortSignal) => Promise<T>) {
  const [epoch, setEpoch] = useState(0);
  const [snapshot, setSnapshot] = useState<{ key: string; epoch: number; value?: T; error?: string }>();
  const refresh = useCallback(() => setEpoch((value) => value + 1), []);
  useEffect(() => {
    const abort = new AbortController();
    loader(abort.signal).then((value) => {
      if (!abort.signal.aborted) setSnapshot({ key, epoch, value });
    }).catch((error: unknown) => {
      if (!abort.signal.aborted) setSnapshot((current) => ({
        key, epoch, value: current?.key === key ? current.value : undefined,
        error: errorMessage(error, 'This view could not be loaded.'),
      }));
    });
    return () => abort.abort();
  }, [epoch, key, loader]);
  const current = snapshot?.key === key ? snapshot : undefined;
  return { value: current?.value, error: current?.error, loading: current?.epoch !== epoch, refresh };
}
