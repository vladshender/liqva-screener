import { useEffect, useRef, useState } from 'react';
import * as api from '../../api/v2';
import { utc } from '../markets/plot';
import { NativeData } from './NativeData';
import type { NativeDataset } from '../../api/native';
import { ManualSync } from './ManualSync';
import { Mt5Import } from './Mt5Import';

export const marketName = (market: api.Market) => market === 'spot' ? 'Spot' : 'Perpetual';
const terminal = ['succeeded', 'failed', 'cancelled', 'interrupted'];
const phases: Record<string, string> = { queued: 'У черзі', running: 'Нормалізація', validating: 'Перевірка й агрегація',
  committing: 'Фіксація snapshot', succeeded: 'Імпорт завершено', failed: 'Імпорт не виконано', cancelled: 'Скасовано', interrupted: 'Перервано під час restart' };
export function importRecovery(code: string | null): { message: string; retry: boolean } {
  if (code === 'revision_unavailable') return { message: api.revisionRecovery, retry: false };
  if (code === 'identity_conflict' || code === 'coverage_regression' || code === 'source_changed') return { message: 'Конфлікт або зміна джерела. Перевірте provenance і зареєстроване джерело; повторення без виправлення не допоможе.', retry: false };
  if (code?.startsWith('disk_')) return { message: 'Недостатньо місця або помилка сховища. Усуньте причину перед новою спробою.', retry: true };
  if (code === 'validation_failed') return { message: 'Джерело не пройшло перевірку. Перевірте schema та manifest перед новим імпортом.', retry: false };
  if (code === 'process_interrupted') return { message: 'Попередній процес імпорту перервано. Частковий dataset не опубліковано. Нова спроба створить нову операцію.', retry: true };
  if (code === 'cancelled') return { message: 'Операцію зупинено. Частковий dataset не опубліковано.', retry: true };
  return { message: code ? 'Імпорт не виконано. Перевірте джерело й діагностику перед новим імпортом.' : '', retry: !code };
}
export function Data({ onImported, datasets, selection, openLab, openNative, refreshSeries, visible, forCharts, sessionLost }: { onImported: (job: api.Job, source: api.Source) => Promise<void>; datasets: api.Series[]; selection: Record<api.Market, string>; openLab: (source: api.Series) => void; openNative: (source: NativeDataset) => void; refreshSeries: () => Promise<api.Series[]>; visible:boolean; /** The page was opened from a section whose data are in the collapsed block. */ forCharts:boolean; sessionLost: (error: unknown) => void }) {
  const [nativeRefresh,setNativeRefresh]=useState(0);
  // Closed or not, everything inside stays mounted, so a started work goes on.
  const [more, setMore] = useState(false), [came, setCame] = useState(false);
  if (came !== (visible && forCharts)) { setCame(!came); if (!came) setMore(true); }
  const syncHeading = useRef<HTMLHeadingElement>(null);
  const [sources, setSources] = useState<api.Source[]>([]), [error, setError] = useState(''), [loading, setLoading] = useState(true);
  const [catalog, setCatalog] = useState<api.CatalogEntry[]>([]);
  const [active, setActive] = useState<{ job: api.Job; source: api.Source } | null>(null), [pending, setPending] = useState(false);
  const [diagnostics, setDiagnostics] = useState<Record<string, unknown> | null>(null);
  const keys = useRef(new Map<string, { key: string; retryOf?: string }>()), submitting = useRef(false);
  const controller = useRef<AbortController | null>(null), reported = useRef('');
  const refresh = () => {
    controller.current?.abort(); const c = new AbortController(); controller.current = c;
    setLoading(true); setError('');
    Promise.all([api.sources(c.signal), api.instruments(c.signal)]).then(([sources, catalog]) => { if (!c.signal.aborted) { setSources(sources); setCatalog(catalog); } }).catch(e => { if (!c.signal.aborted) setError(api.errorLabel(e)); }).finally(() => { if (!c.signal.aborted) setLoading(false); });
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
  const start = async (source: api.Source, retryOf?: string) => {
    if (submitting.current) return;
    submitting.current = true;
    setPending(true); setError('');
    try {
      let attempt = keys.current.get(source.file_id);
      // Rotate once per terminal job; an uncertain POST result keeps this attempt.
      if (!attempt || (retryOf && attempt.retryOf !== retryOf)) {
        attempt = { key: crypto.randomUUID(), retryOf }; keys.current.set(source.file_id, attempt);
      }
      setActive({ source, job: await api.importSource(source, attempt.key) });
    }
    catch (e) { setError(api.errorLabel(e)); }
    finally { submitting.current = false; setPending(false); }
  };
  const cancel = async () => {
    if (!active) return;
    try { setActive({ ...active, job: await api.cancel(active.job.job_id) }); }
    catch (e) { setError(api.errorLabel(e)); }
  };
  const busy = pending || !!(active && !terminal.includes(active.job.state));
  const recovery = importRecovery(active?.job.error_code ?? null);
  return <section className="data-hub" aria-labelledby="data-title">
    <header className="page-heading data-hub-heading">
      <div><h2 id="data-title">Дані</h2><p className="muted">Історія валютних пар, на якій перевіряємо сетапи.</p></div>
    </header>
    <Mt5Import visible={visible} sessionLost={sessionLost} />
    <details className="data-more" open={more} onToggle={e => setMore(e.currentTarget.open)}><summary><strong>Дані для графіків і криптовалют</strong><span>для перевірки сетапів не потрібні</span></summary>
      <div className="data-actions">
        <button disabled={loading} onClick={()=>{
          setNativeRefresh(n=>n+1);
          refresh();
          refreshSeries().catch(e=>setError(api.errorLabel(e)));
        }}>Оновити список</button>
        <button className="primary" onClick={()=>syncHeading.current?.focus()}>Оновити історію</button>
      </div>
    <div className="data-grid">
    <NativeData refreshToken={nativeRefresh} openChart={openNative} chartSeries={<section className="chart-series" aria-labelledby="datasets-title">
      <h4 id="datasets-title">Дані для графіків</h4>
      <p className="muted">Графіки використовують окремо імпортовані серії.</p>
      {catalog.length > 0 && <details><summary>Каталог інструментів · доступність для графіків</summary>{catalog.map(i => <p key={i.instrument_id}>{i.instrument.symbol} · {i.instrument.market} · {datasets.some(s => s.instrument_id === i.instrument_id) ? 'Імпортована серія у списку нижче' : 'Серію для графіків ще не імпортовано'}. {i.instrument.market === 'forex' ? 'Bid/Ask-котирування. Обсяг виконань, Delta та CVD недоступні.' : 'Виконані угоди. Якість перевіряється окремо.'} Модель не кваліфікована.</p>)}</details>}
      {!datasets.length && <p className="muted">Серій для графіків немає. Імпортуйте зареєстроване джерело.</p>}
      {datasets.map(s => <article className="dataset" key={s.series_id} data-selected={selection[s.market] === s.series_id}><div><h3>{s.instrument.symbol} · {marketName(s.market)} / {s.feed.toUpperCase()}</h3>
        <p className="dataset-state">{selection[s.market] === s.series_id ? 'Вибрано для графіка' : 'Не вибрано для графіка'} · {s.available ? 'ревізія доступна' : 'ревізія недоступна'}</p>
        <p className="source-label">UTC {utc(s.from_us).slice(0, 10)} — {utc((BigInt(s.to_us) - 1n).toString()).slice(0, 10)}</p>
        {!s.available && <p className="warning">Ревізія недоступна. Повторний імпорт у цей store її не відновлює.</p>}
        <details><summary>Незмінний · джерело та версії</summary><p className="mono break">Series {s.series_id}<br />Revision {s.revision_id}<br />UTC [{utc(s.from_us)}, {utc(s.to_us)})<br />{s.source_profile} · {s.metadata_version} · {s.normalizer_version}</p><p>Критерій: {s.validation_methods.join(', ')}</p></details></div>
        <button className="primary" onClick={() => openLab(s)}>Відкрити графік →</button></article>)}
    </section>} />
    <ManualSync visible={visible} refreshNative={()=>setNativeRefresh(n=>n+1)} headingRef={syncHeading} working={()=>setMore(true)} />
    <section className="data-card local-import" aria-labelledby="import-title">
      <h3 id="import-title">Локальний імпорт</h3>
      <p className="muted">Окремо від оновлення архіву.</p>
    {loading && <p role="status">Завантаження каталогу…</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {!loading && !sources.length && !error && <p className="empty"><strong>Немає зареєстрованих джерел</strong><br/>Налаштуйте локальну папку імпорту та перезапустіть застосунок.</p>}
    <div className="source-list">{sources.map(source => <article className="source" key={source.file_id}>
      <div><h4>{source.name} · {source.date} UTC</h4>
      <details><summary>Джерело / manifest / критерій</summary><dl><dt>Критерій покриття</dt><dd>{source.validation_method}</dd><dt>Schema</dt><dd>{source.schema_id}</dd><dt>Розмір</dt><dd>{source.size} bytes</dd><dt>SHA256</dt><dd>{source.sha256}</dd><dt>File ID</dt><dd>{source.file_id}</dd></dl></details></div>
      <p>{marketName(source.market)} · <span className="badge">{source.feed.toUpperCase()}</span></p>
      <p className="source-label">{source.source_profile}<br /><span className="mono">{source.schema_id}</span></p>
      <button disabled={busy} aria-label={`Імпортувати ${marketName(source.market)} ${source.feed}`} onClick={() => start(source)}>{busy && active?.source.file_id === source.file_id ? 'Обробляється…' : 'Імпортувати'}</button>
    </article>)}</div>
    <button onClick={refresh} disabled={loading}>Оновити список джерел</button>
    {sources.length > 0 && <p className="muted">Кількість записів AGG не визначає кількість виконаних угод.</p>}
    {active && <article className="job" aria-live="polite"><div className="section-heading"><h3>{phases[active.job.state]} · {marketName(active.source.market)} / {active.source.feed.toUpperCase()}</h3>
      {!terminal.includes(active.job.state) && <button disabled={active.job.state === 'committing' || active.job.cancellation_requested} onClick={cancel}>Скасувати імпорт</button>}
      </div><div className="import-progress">
      <ol className="import-stages"><li>Джерело</li><li aria-current={active.job.state === 'running' ? 'step' : undefined}>Нормалізація</li><li aria-current={active.job.state === 'validating' ? 'step' : undefined}>Перевірка / агрегація</li><li aria-current={active.job.state === 'committing' ? 'step' : undefined}>Фіксація</li></ol>
      <p className="mono">{!terminal.includes(active.job.state) && <span className="activity" aria-hidden="true">● ● ●</span>} Оброблено рядків: <strong>{active.job.progress_rows}</strong>{!terminal.includes(active.job.state) && ' · загальна кількість ще невідома'}</p>
      {active.job.cancellation_requested && !terminal.includes(active.job.state) && <p className="warning">Скасування запитано, очікування завершення worker. Новий імпорт ще недоступний.</p>}
      {active.job.state === 'committing' && <p className="warning">Атомарна фіксація dataset. Скасування недоступне; очікуйте результату.</p>}
      {active.job.error_code && <p role="alert" className="error">{recovery.message} Код: {active.job.error_code}. Попередній committed snapshot збережено.</p>}
      {!terminal.includes(active.job.state) && <p className="muted">До завершення фіксації dataset недоступний. Попередній готовий набір збережено.</p>}
      {active.job.state === 'cancelled' && <p>Імпорт скасовано після завершення worker. Частковий dataset не опубліковано.</p>}
      {active.job.state === 'interrupted' && <p>Попередній процес перервано. Частковий dataset не опубліковано.</p>}
      {recovery.retry && ['failed', 'interrupted', 'cancelled'].includes(active.job.state) && <button disabled={pending} onClick={() => start(active.source, active.job.job_id)}>Нова спроба</button>}
      <details><summary>Деталі операції</summary><p className="mono break">Job {active.job.job_id} · {active.job.phase}<br />Revision {active.job.revision_id ?? '—'}</p></details></div>
    </article>}
    <details className="diagnostics"><summary onClick={async () => { try { setDiagnostics(api.object(api.object(await api.request('/diagnostics')).data)); } catch (e) { setError(api.errorLabel(e)); } }}>Сховище та діагностика</summary>
      {diagnostics && <p>Режим: історичне дослідження · Аналітичний worker: {diagnostics.heavy_busy === true ? 'зайнятий' : 'вільний'} · Вільно на диску: {String(diagnostics.disk_free_bytes)} bytes · Недоступних revisions: {String(diagnostics.unavailable_revisions)}</p>}</details>
    </section>
    </div>
    </details>
    {!more && <p className="muted">Для перевірки сетапів потрібні лише два блоки вище.</p>}
  </section>;
}
