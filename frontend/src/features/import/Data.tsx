import { useEffect, useRef, useState } from 'react';
import * as api from '../../api/client';

export const marketName = (market: api.Market) => market === 'spot' ? 'Spot' : 'Perpetual';
const terminal = ['succeeded', 'failed', 'cancelled', 'interrupted'];
const phases: Record<string, string> = { queued: 'У черзі', running: 'Нормалізація', validating: 'Перевірка й агрегація',
  committing: 'Фіксація snapshot', succeeded: 'Імпорт завершено', failed: 'Імпорт не виконано', cancelled: 'Скасовано', interrupted: 'Перервано під час restart' };
export function Data({ onImported }: { onImported: (job: api.Job, source: api.Source) => Promise<void> }) {
  const [sources, setSources] = useState<api.Source[]>([]), [error, setError] = useState(''), [loading, setLoading] = useState(true);
  const [active, setActive] = useState<{ job: api.Job; source: api.Source } | null>(null), [pending, setPending] = useState(false);
  const [diagnostics, setDiagnostics] = useState<Record<string, unknown> | null>(null);
  const keys = useRef(new Map<string, string>()), controller = useRef<AbortController | null>(null), reported = useRef('');
  const refresh = () => {
    controller.current?.abort(); const c = new AbortController(); controller.current = c;
    setLoading(true); setError('');
    api.sources(c.signal).then(setSources).catch(e => { if (!c.signal.aborted) setError(api.errorLabel(e)); }).finally(() => { if (!c.signal.aborted) setLoading(false); });
  };
  useEffect(() => { refresh(); return () => controller.current?.abort(); }, []);
  useEffect(() => {
    if (!active || terminal.includes(active.job.state)) return;
    const c = new AbortController(); let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const updated = await api.job(active.job.job_id, c.signal);
        if (c.signal.aborted) return;
        setActive({ ...active, job: updated });
        if (!terminal.includes(updated.state)) timer = setTimeout(poll, 300);
      } catch (e) { if (!c.signal.aborted) { setError(api.errorLabel(e)); timer = setTimeout(poll, 1500); } }
    };
    timer = setTimeout(poll, 200);
    return () => { c.abort(); clearTimeout(timer); };
  }, [active?.job.job_id, active?.job.state]);
  useEffect(() => {
    if (!active || active.job.state !== 'succeeded' || reported.current === active.job.job_id) return;
    reported.current = active.job.job_id; keys.current.delete(active.source.file_id);
    onImported(active.job, active.source).catch(e => setError(api.errorLabel(e)));
  }, [active]);
  const start = async (source: api.Source) => {
    setPending(true); setError('');
    let key = keys.current.get(source.file_id);
    if (!key) { key = crypto.randomUUID(); keys.current.set(source.file_id, key); }
    try { setActive({ source, job: await api.importSource(source, key) }); }
    catch (e) { setError(api.errorLabel(e)); }
    finally { setPending(false); }
  };
  const cancel = async () => {
    if (!active) return;
    try { setActive({ ...active, job: await api.cancel(active.job.job_id) }); }
    catch (e) { setError(api.errorLabel(e)); }
  };
  const busy = pending || !!(active && !terminal.includes(active.job.state));
  return <section aria-labelledby="data-title">
    <div className="section-heading"><div><h2 id="data-title">Дані та імпорт</h2><p>Оберіть зареєстроване локальне джерело. Оригінали залишаються незмінними.</p></div>
      <button onClick={refresh} disabled={loading}>Оновити список</button></div>
    {loading && <p role="status">Завантаження каталогу…</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {!loading && !sources.length && !error && <p className="empty">Немає зареєстрованих джерел. Налаштуйте managed inbox локально та перезапустіть застосунок.</p>}
    <div className="source-grid">{sources.map(source => <article className="source" key={source.file_id}>
      <h3>{marketName(source.market)} <span className="badge">{source.feed.toUpperCase()}</span></h3>
      <p>{source.name}</p><dl><dt>UTC день</dt><dd>{source.date}</dd><dt>Джерело</dt><dd>{source.source_profile}</dd>
        <dt>Schema</dt><dd>{source.schema_id}</dd><dt>Розмір</dt><dd>{source.size} bytes</dd>
        <dt>Критерій покриття</dt><dd>{source.validation_method}</dd></dl>
      <details><summary>Provenance</summary><p className="mono break">SHA256 {source.sha256}</p><p className="mono break">File ID {source.file_id}</p></details>
      <button disabled={busy} onClick={() => start(source)}>Імпортувати {marketName(source.market)} {source.feed}</button>
    </article>)}</div>
    {active && <article className="job" aria-live="polite"><h3>{phases[active.job.state]} · {marketName(active.source.market)} {active.source.feed.toUpperCase()}</h3>
      <p>Оброблено рядків: <strong>{active.job.progress_rows}</strong>{active.job.cancellation_requested && ' · Скасування запитано, очікування завершення worker'}</p>
      <p className="mono break">Job {active.job.job_id}</p>
      {active.job.error_code === 'revision_unavailable' && <p role="alert" className="error">{api.revisionRecovery}</p>}
      {active.job.error_code && <p className="error">Причина: {active.job.error_code}. Попередній committed snapshot збережено.</p>}
      {!terminal.includes(active.job.state) && <button disabled={active.job.state === 'committing' || active.job.cancellation_requested} onClick={cancel}>Скасувати імпорт</button>}
      {active.job.error_code !== 'revision_unavailable' && ['failed', 'interrupted', 'cancelled'].includes(active.job.state) && <button onClick={() => { keys.current.delete(active.source.file_id); start(active.source); }}>Нова спроба</button>}
    </article>}
    <div className="diagnostics"><button onClick={async () => { try { setDiagnostics(api.object(api.object(await api.request('/diagnostics')).data)); } catch (e) { setError(api.errorLabel(e)); } }}>Стан локального сервера</button>
      {diagnostics && <p>Режим: historical research · Аналітичний worker: {diagnostics.heavy_busy === true ? 'зайнятий' : 'вільний'} · Вільно на диску: {String(diagnostics.disk_free_bytes)} bytes · Недоступних revisions: {String(diagnostics.unavailable_revisions)}</p>}</div>
  </section>;
}
