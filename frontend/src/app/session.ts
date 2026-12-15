import { useCallback, useEffect, useRef, useState } from 'react';
import * as api from '../api/v2';
import { healthLabel } from '../api/status';

export function useSession(startupToken: string | null) {
  const [access, setAccess] = useState<'loading' | 'ready' | 'locked'>('loading');
  const [status, setStatus] = useState('Перевірка локального сервера…'), [error, setError] = useState('');
  const [datasets, setDatasets] = useState<api.Series[]>([]);
  const nextRefreshId = useRef(0);
  const appliedRefresh = useRef<{ id: number; datasets: api.Series[] } | null>(null);
  const refresh = useCallback(async () => {
    const id = ++nextRefreshId.current;
    const data = await api.series();
    const applied = appliedRefresh.current;
    // Import selection uses the same snapshot that the catalog displays.
    if (applied && id < applied.id) return applied.datasets;
    appliedRefresh.current = { id, datasets: data };
    setDatasets(data);
    return data;
  }, []);
  useEffect(() => {
    const c = new AbortController();
    fetch('/api/v1/health', { signal: c.signal }).then(r => r.json()).then(v => { if (!c.signal.aborted) setStatus(healthLabel(v)); })
      .catch(() => { if (!c.signal.aborted) setStatus('Сервер недоступний'); });
    api.authorize(startupToken, c.signal).then(async () => {
      const data = await api.series(c.signal);
      if (!c.signal.aborted) { setDatasets(data); setAccess('ready'); }
    }).catch(e => { if (!c.signal.aborted) { setAccess('locked'); setError(startupToken && e instanceof api.ApiError && e.code === 'invalid_parameters'
      ? 'Bootstrap-посилання некоректне. Відкрийте нове посилання локального launcher.' : api.errorLabel(e)); } });
    return () => c.abort();
  }, [startupToken]);
  const lock = useCallback((cause: unknown) => { setAccess('locked'); setError(api.errorLabel(cause)); }, []);
  return { access, status, error, datasets, refresh, lock };
}
