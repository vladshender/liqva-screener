import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../../api/client';
import { finished, hypothesisCancel, hypothesisJob, hypothesisStart, launchFailure, type HypothesisBody,
  type HypothesisJob } from '../../api/hypotheses';
import { clearHypothesisIntent, discardHypothesisIntent, readHypothesisIntent, saveHypothesisIntent,
  type HypothesisIntent } from './hypothesisIntent';

const POLL_MS = 1000;

// The request outlives the component: leaving the page must neither cancel it nor lose its answer.
let pending: {key: string; answer: Promise<HypothesisJob>} | null = null;
function post(intent: HypothesisIntent): Promise<HypothesisJob> {
  if (pending?.key === intent.key) return pending.answer;
  const answer = hypothesisStart(intent.body, intent.key).then(job => {
    try {
      const stored = readHypothesisIntent(sessionStorage);
      if (stored?.key === intent.key) saveHypothesisIntent(sessionStorage, {...stored, job_id: job.job_id});
    } catch { /* the page keeps the job id in its address; a repeat still uses the same key */ }
    return job;
  }).finally(() => { if (pending?.answer === answer) pending = null; });
  pending = {key: intent.key, answer};
  return answer;
}

export type Attempt = {state: 'preparing' | 'unknown' | 'rejected' | 'conflict'; error: unknown};
type Stored = {intent: HypothesisIntent | null; damaged: boolean};
function restore(): Stored {
  try { return {intent: readHypothesisIntent(sessionStorage), damaged: false}; }
  catch { return {intent: null, damaged: true}; }
}
const unsaved = 'Не вдалося зберегти запит у цій вкладці, тому його не надіслано. Без збереження повтор міг би створити другий запуск.';
const uncleared = 'Не вдалося прибрати збережений запит. Перезавантажте сторінку й повторіть.';

/**
 * One press = one run. The request and its key are stored before the POST, every repeat sends the same pair,
 * and only the server's own refusal lets the user drop it.
 */
export function useHypothesisLaunch({linkedJob, linkJob, succeeded, sessionLost}: {
  linkedJob: string | null; linkJob: (id: string | null) => void;
  succeeded: (id: string, awaited: boolean) => void; sessionLost: (error: unknown) => void;
}) {
  const [{intent, damaged}, setStored] = useState(restore);
  const [attempt, setAttempt] = useState<Attempt | null>(() => intent && intent.job_id === null
    ? {state: pending?.key === intent.key ? 'preparing' : 'unknown', error: null} : null);
  const [known, setKnown] = useState<HypothesisJob | null>(null);
  const [missing, setMissing] = useState<string | null>(null);
  const [pollError, setPollError] = useState<unknown>(null);
  const [cancelling, setCancelling] = useState(false);
  const [reads, read] = useState(0);
  const [storageError, setStorageError] = useState('');
  const sending = useRef(false), alive = useRef(true);
  const pressed = useRef<string | null>(null), awaited = useRef<string | null>(null), notified = useRef<string | null>(null);
  const callbacks = useRef({linkJob, succeeded, sessionLost});
  callbacks.current = {linkJob, succeeded, sessionLost};

  // A link names its run explicitly, so it wins over the stored request without touching it.
  const own = !linkedJob || linkedJob === intent?.job_id;
  const id = linkedJob ?? intent?.job_id ?? null;
  const job = known?.job_id === id ? known : null;

  const accept = (value: HypothesisJob) => {
    setKnown(value); setMissing(null); setPollError(null);
    if (!finished(value)) awaited.current = value.job_id;
    else if (value.run_id && notified.current !== value.run_id) {
      notified.current = value.run_id;
      callbacks.current.succeeded(value.run_id, awaited.current === value.job_id);
    }
  };
  /** `press`: the user is waiting for this very answer. A reload or a return to the page sends without one. */
  const send = async (value: HypothesisIntent, press = false) => {
    if (sending.current) return;
    sending.current = true;
    setAttempt({state: 'preparing', error: null});
    try {
      const started = await post(value);
      if (!alive.current) return;
      if (press) pressed.current = started.job_id;
      setStored({intent: {...value, job_id: started.job_id}, damaged: false});
      setAttempt(null);
      callbacks.current.linkJob(started.job_id);
      accept(started);
    } catch (error) {
      if (!alive.current) return;
      setAttempt({state: launchFailure(error), error});
      if (error instanceof ApiError && error.status === 401) callbacks.current.sessionLost(error);
    } finally { sending.current = false; }
  };

  useEffect(() => {
    alive.current = true;
    if (intent && pending?.key === intent.key) void send(intent);
    return () => { alive.current = false; };
  }, []);

  useEffect(() => {
    if (!id || cancelling || missing === id || job && finished(job)) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      let wait = POLL_MS;
      try {
        const value = await hypothesisJob(id, controller.signal);
        if (controller.signal.aborted) return;
        accept(value);
        if (finished(value)) return;
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) return callbacks.current.sessionLost(error);
        if (error instanceof ApiError && error.status === 404) return setMissing(id);
        if (error instanceof ApiError) wait = Math.max(wait, error.retryAfter * 1000);
        setPollError(error);
      }
      timer = setTimeout(poll, wait);
    };
    // The launch answer is itself a fresh state; anything else is read at once.
    timer = setTimeout(poll, job && !reads ? POLL_MS : 0);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, cancelling, missing, reads]);

  /** True when the request was stored and sent. */
  const start = (body: HypothesisBody, symbol: string): boolean => {
    if (sending.current || intent || damaged || linkedJob) return false;
    const value: HypothesisIntent = {version: 'hypothesis-intent-v1', body, key: crypto.randomUUID(), symbol, job_id: null};
    try { saveHypothesisIntent(sessionStorage, value); setStorageError(''); }
    catch { setStorageError(unsaved); return false; }
    setStored({intent: value, damaged: false});
    void send(value, true);
    return true;
  };
  const repeat = () => { if (intent && intent.job_id === null) void send(intent, true); };
  /** Once for a press: whether the launch on the screen is the one the user has just started. */
  const takePress = () => { const mine = id !== null && pressed.current === id; pressed.current = null; return mine; };
  const cancel = async () => {
    if (!id || cancelling || !job || job.state !== 'running') return;
    setCancelling(true); setPollError(null);
    try { const value = await hypothesisCancel(id); if (alive.current) accept(value); }
    catch (error) {
      if (!alive.current) return;
      if (error instanceof ApiError && error.status === 401) callbacks.current.sessionLost(error);
      else if (error instanceof ApiError && error.status === 404) setMissing(id);
      else setPollError(error);
    } finally { if (alive.current) setCancelling(false); }
  };
  /** Forgets a refused or finished request; a request with an unknown outcome is never dropped. */
  const leave = () => {
    if (sending.current || attempt?.state === 'unknown' && own) return false;
    try {
      if (damaged && !linkedJob) discardHypothesisIntent(sessionStorage);
      else if (own && intent) clearHypothesisIntent(sessionStorage, intent);
    } catch { setStorageError(uncleared); return false; }
    if (own) { setStored({intent: null, damaged: false}); setAttempt(null); }
    setStorageError(''); setKnown(null); setMissing(null); setPollError(null);
    callbacks.current.linkJob(null);
    return true;
  };
  return {intent: own ? intent : null, attempt: id ? null : attempt, damaged: damaged && !id, id, job, missing: missing === id && id !== null,
    pollError, cancelling, storageError, locked: !!intent || !!linkedJob || damaged, start, repeat, takePress, cancel, leave, refresh: () => read(n => n + 1)};
}
export type HypothesisLaunch = ReturnType<typeof useHypothesisLaunch>;
