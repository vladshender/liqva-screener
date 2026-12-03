// Both completion paths are guarded even when a transport ignores cancellation.
export async function settleRead<T>(load: (signal: AbortSignal) => Promise<T>, signal: AbortSignal,
  done: (value: T) => void, failed: (error: unknown) => void): Promise<void> {
  try { const value = await load(signal); if (!signal.aborted) done(value); }
  catch (error) { if (!signal.aborted) failed(error); }
}
