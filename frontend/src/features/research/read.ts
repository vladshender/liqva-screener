import { useEffect, useState } from 'react';
import { ApiError } from '../../api/client';

// Both completion paths are guarded even when a transport ignores cancellation.
export async function settleRead<T>(load: (signal: AbortSignal) => Promise<T>, signal: AbortSignal,
  done: (value: T) => void, failed: (error: unknown) => void): Promise<void> {
  try { const value = await load(signal); if (!signal.aborted) done(value); }
  catch (error) { if (!signal.aborted) failed(error); }
}
export function useRead<T>(load: (signal: AbortSignal) => Promise<T>, key: string | null, sessionLost: (error: unknown) => void) {
  const [state, setState] = useState<{key: string | null; data?: T; error?: unknown}>({key});
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setState({key});
    if (key !== null) void settleRead(load, controller.signal, data => setState({key, data}), error => {
      if (error instanceof ApiError && error.status === 401) sessionLost(error);
      else setState({key, error});
    });
    return () => controller.abort();
    // The explicit key is the read identity; inline loaders do not restart requests.
  }, [key, attempt]);
  return {...(state.key === key ? state : {key}), retry: () => retry(n => n + 1)};
}
