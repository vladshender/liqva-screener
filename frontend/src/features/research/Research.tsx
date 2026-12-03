import { useEffect, useRef, useState } from 'react';
import { ApiError, errorLabel } from '../../api/client';
import { researchAvailability, researchHistory, researchResult, type StudyResult } from '../../api/research';
import { settleRead } from './read';
import {StudySetup} from './StudySetup';

function useRead<T>(load: (signal: AbortSignal) => Promise<T>, key: string, sessionLost: (error: unknown) => void) {
  const [state, setState] = useState<{key: string; data?: T; error?: unknown}>({key});
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setState({key});
    void settleRead(load, controller.signal, data => setState({key, data}), error => {
      if (error instanceof ApiError && error.status === 401) sessionLost(error);
      else setState({key, error});
    });
    return () => controller.abort();
    // The explicit key is the read identity; inline loaders do not restart requests.
  }, [key, attempt]);
  return {...(state.key === key ? state : {key}), retry: () => retry(n => n + 1)};
}
function Failure({error, retry}: {error: unknown; retry: () => void}) {
  const message = error instanceof Error && error.message === 'invalid_response' ? 'Некоректна відповідь сервера (invalid_response). Результат не показано.' :
    error instanceof ApiError && error.code === 'not_found' ? 'Збережений запуск не знайдено.' :
    error instanceof ApiError && error.code === 'study_unavailable' ? 'Збережений результат або його артефакт недоступний чи пошкоджений.' : errorLabel(error);
  return <div className="research-message"><p className="error" role="alert">{message}</p><button onClick={retry}>Повторити запит</button></div>;
}
function Copy({label, value}: {label: string; value: string}) {
  const [notice, setNotice] = useState('');
  return <div className="research-copy"><span>{label}</span><code>{value}</code><button aria-label={`Копіювати ${label}`} onClick={async () => {
    try { await navigator.clipboard.writeText(value); setNotice('Скопійовано'); } catch { setNotice('Копіювання недоступне; виділіть точний текст.'); }
  }}>Копіювати</button><span role="status">{notice}</span></div>;
}
// Date is presentation only; microseconds remain exact, including the submillisecond suffix.
export function utc(value: string): string {
  const t = BigInt(value);
  return new Date(Number(t / 1000n)).toISOString().replace(/\.\d{3}Z$/, '') + '.' + (t % 1000000n).toString().padStart(6, '0') + 'Z';
}
export function Research({runId, invalidRun, select, href, goData, sessionLost}: {
  runId: string | null; invalidRun: boolean; select: (id: string | null) => void; href: (id: string) => string; goData: () => void; sessionLost: (error: unknown) => void;
}) {
  const available = useRead(researchAvailability, 'availability', sessionLost);
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const after = cursors.at(-1) ?? null;
  const history = useRead(signal => researchHistory(after, signal), after ?? 'first', sessionLost);
  return <section className="research" aria-label="Збережені дослідження">
    <StudySetup sessionLost={sessionLost} onResult={id=>{select(id);if(id)history.retry();}} />
    <div className="research-availability">
      <span className="badge">Лише перегляд</span>
      {available.error ? <Failure error={available.error} retry={available.retry} /> : available.data ? <p>
        {available.data.reason === 'native_store_unconfigured' ? 'Native store не налаштовано.' : 'Покриття native даних невідоме.'}
        {' '}Нові production дослідження недоступні; збережені результати можна переглядати. <button onClick={goData}>До Даних</button></p> : <p role="status">Перевірка доступності…</p>}
    </div>
    <div className="section-heading"><h3>Історія запусків</h3><button onClick={() => { if (after !== null) setCursors([null]); else history.retry(); available.retry(); }}>Оновити історію</button></div>
    <p className="muted research-caption">UUID за зростанням · до 25 записів на сторінці. Дата не визначає порядок.</p>
    {history.error ? <Failure error={history.error} retry={history.retry} /> : history.data ? <>
      {history.data.length === 0 ? <p className="research-message">{after === null ? 'Збережених досліджень ще немає.' : 'Більше записів немає.'}</p> :
        <div className="research-scroll" tabIndex={0} aria-label="Історія запусків, таблиця"><table className="research-table"><caption className="sr-only">Збережені Event Study</caption><thead><tr><th scope="col">Запуск / UUID</th><th scope="col">Створено / UTC</th><th scope="col">Result ID</th></tr></thead><tbody>
          {history.data.map(row => <tr key={row.id} aria-selected={row.id === runId}><th scope="row"><a href={href(row.id)} aria-current={row.id === runId ? 'true' : undefined} onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) { e.preventDefault(); select(row.id); } }}>{row.id}</a>
            {row.parent_id && <span className="muted research-parent">Parent: {row.parent_id}</span>}</th><td className="mono">{utc(row.created_us)}</td><td className="mono research-id">{row.result_id}</td></tr>)}
        </tbody></table></div>}
      <div className="native-pages"><button disabled={cursors.length === 1} onClick={() => setCursors(c => c.slice(0, -1))}>Попередня історія</button>
        <button disabled={history.data.length !== 25} onClick={() => { const last = history.data?.at(-1); if (last) setCursors(c => [...c, last.id]); }}>Наступна історія</button></div>
    </> : <p role="status" className="research-message">Завантаження історії…</p>}
    {invalidRun ? <p className="error research-message" role="alert">Некоректний UUID запуску в посиланні. Виберіть запис з історії.</p> : runId ?
      <SavedResult key={runId} id={runId} href={href} select={select} sessionLost={sessionLost} /> : <p className="research-message muted">Виберіть запуск, щоб переглянути збережений результат.</p>}
  </section>;
}
function SavedResult({id, href, select, sessionLost}: {id: string; href: (id: string) => string; select: (id: string | null) => void; sessionLost: (error: unknown) => void}) {
  const result = useRead(signal => researchResult(id, signal), id, sessionLost);
  return <section className="research-result" aria-label="Результат Event Study">
    <div className="section-heading"><h3>Event Study / збережений результат</h3><button onClick={() => select(null)}>Закрити результат</button></div>
    <p className="mono research-run">{id}</p>
    {result.error ? <Failure error={result.error} retry={result.retry} /> : result.data ? <ResultDetails value={result.data} href={href} select={select} /> : <p role="status">Завантаження вибраного результату…</p>}
  </section>;
}
function ResultDetails({value, href, select}: {value: StudyResult; href: (id: string) => string; select: (id: string) => void}) {
  const {record, output: o, manifest: m} = value, p = o.protocol, bars = p.series.bars;
  const instrument = JSON.parse(bars.dataset.identity_json).instrument;
  const [page, setPage] = useState(0), [cohort, setCohort] = useState<'event' | 'control'>('event');
  const title = useRef<HTMLParagraphElement>(null);
  useEffect(() => { title.current?.focus(); }, []);
  const rows = o.outcomes.filter(row => row.cohort === cohort), shown = rows.slice(page * 20, (page + 1) * 20);
  return <>
    <p ref={title} tabIndex={-1} className="research-limits"><strong>Descriptive only{m.provenance.synthetic ? ' · SYNTHETIC' : ''}</strong> · Forward price return, не торговий PnL чи підтвердження edge.
      {' '}Latest-final, не point-in-time. Медіана, bootstrap/CI та significance не обчислені. {m.provenance.synthetic && 'Синтетичний результат не кваліфікує реальні джерела.'}</p>
    <p>{instrument.symbol} / {instrument.market} · Horizons: {p.horizons_us.map(t=>`${BigInt(t)/1000000n}s + ${BigInt(t)%1000000n}μs`).join(' / ')}</p>
    <div className="research-protocol"><div><h4>Протокол</h4><dl>
      <dt>TF / swing</dt><dd className="mono">{bars.timeframe_s}s · {p.series.spec.side} · left {p.series.spec.left} / right {p.series.spec.right}</dd>
      <dt>Діапазон / UTC</dt><dd className="mono">{utc(p.range.start_us)} → {utc(p.range.end_us)} (exclusive)</dd>
      <dt>Горизонти / μs</dt><dd className="mono">{p.horizons_us.join(' / ')}</dd>
      <dt>Basis / overlap</dt><dd>{p.basis} / {p.overlap}</dd><dt>Max delay / lag / μs</dt><dd className="mono">{p.max_delay_us} / {bars.lag_us}</dd>
      <dt>Якість</dt><dd>{bars.quality.profile_id} · latest-final-not-point-in-time</dd>
    </dl></div><div><h4>Зафіксований input</h4><Copy label="Revision" value={bars.dataset.revision_id} /><Copy label="Series ID" value={bars.dataset.series_id} />
      <details><summary>Controls / точні UTC та межі</summary>{p.controls_us.length ? p.controls_us.map(t => <Copy key={t} label="Control UTC μs" value={t} />) : <p>Контрольні anchors не задано.</p>}
        <Copy label="Range start μs" value={p.range.start_us} /><Copy label="Range end μs" value={p.range.end_us} /></details></div></div>
    <h4>Описові середні та denominators</h4>
    <p className="muted research-caption">Censored включає excluded та overlap rejected; ці підмножини не додаються повторно. Mean — збережений ratio.</p>
    <div className="research-scroll" tabIndex={0} aria-label="Підсумки за cohort"><table className="research-table"><caption className="sr-only">Backend summaries / exact ratios</caption><thead><tr>
      {['Cohort', 'Горизонт / μs', 'Anchors', 'Eligible / N', 'Censored', 'Excluded', 'Overlap rejected', 'Mean / ratio'].map(h => <th scope="col" key={h}>{h}</th>)}
    </tr></thead><tbody>{o.summaries.map(s => <tr key={s.cohort + s.horizon_us}><th scope="row">{s.cohort === 'event' ? 'Події' : 'Контроль'}</th><td>{s.horizon_us}</td><td>{s.anchors}</td><td>{s.eligible} / {s.mean_denominator}</td><td>{s.censored}</td><td>{s.excluded}</td><td>{s.overlap_rejected}</td><td>{s.mean_return ?? 'Недоступно'}</td></tr>)}</tbody></table></div>
    <details className="research-reasons"><summary>Причини censoring за cohort / горизонтом</summary>{o.summaries.map(s => <p key={s.cohort + s.horizon_us} className="mono">{s.cohort} / {s.horizon_us} μs: {Object.entries(s.censored_reasons).map(([r, n]) => `${r}: ${n}`).join('; ') || 'немає'}</p>)}</details>
    <div className="section-heading"><h4>Події, доступність та exact outcomes</h4><label>Cohort <select aria-label="Cohort" value={cohort} onChange={e => { setCohort(e.target.value as typeof cohort); setPage(0); }}><option value="event">Події</option><option value="control">Контроль</option></select></label></div>
    <div className="research-scroll" tabIndex={0} aria-label="Exact outcomes"><table className="research-table"><caption className="sr-only">{cohort} outcomes</caption><thead><tr><th scope="col">Event / UTC</th><th scope="col">Available at / UTC</th><th scope="col">Горизонт / μs</th><th scope="col">Return / ratio</th><th scope="col">Причина / endpoints</th></tr></thead><tbody>
      {shown.map((row, i) => <tr key={cohort + (page * 20 + i)} data-testid="study-outcome"><th scope="row" className="mono">{utc(row.event_time_us)}</th><td className="mono">{utc(row.available_at_us)}</td><td>{row.horizon_us}</td><td>{row.return_ratio ?? 'Недоступно (censored)'}</td><td>{row.reason ?? 'Eligible'}<OutcomeDetails row={row} /></td></tr>)}
    </tbody></table></div>
    {rows.length === 0 && <p className="research-message">У цьому cohort немає outcomes.</p>}
    <div className="native-pages"><button disabled={page === 0} onClick={() => setPage(n => n - 1)}>Попередні outcomes</button><span>Сторінка {page + 1} · до 20 outcomes</span><button disabled={(page + 1) * 20 >= rows.length} onClick={() => setPage(n => n + 1)}>Наступні outcomes</button></div>
    <details className="research-provenance"><summary>Походження, lineage та обмеження відтворення</summary>
      {record.parent_id ? <p>Parent: <a href={href(record.parent_id)} onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) {e.preventDefault(); select(record.parent_id!);} }}>{record.parent_id}</a></p> : <p>Батьківський запуск не задано.</p>}
      <Copy label="Run UUID" value={record.id} /><Copy label="Посилання на результат" value={location.origin + location.pathname + href(record.id)} />
      <Copy label="Created UTC μs" value={record.created_us} />
      {[['Result ID', o.result_id], ['Protocol ID', o.protocol_id], ['Input ref ID', o.input_ref_id], ['Instrument ID', bars.dataset.instrument_id], ['Input manifest SHA256', bars.dataset.manifest_sha256], ['Manifest SHA256', record.manifest_sha256], ['Output SHA256', record.output_sha256], ['Source SHA256', record.source_sha256], ['Dependency lock SHA256', m.provenance.dependency_lock_sha256]].map(([label, v]) => <Copy key={label} label={label} value={v} />)}
      <p className="mono">{o.algorithm} · {o.numeric_profile}</p><p>App {m.provenance.application_version} · Python {m.provenance.python} · {m.provenance.platform}</p>
      <p>{m.provenance.quality_spec}</p><p>{m.provenance.calendar_cost_engine}</p><p>{m.provenance.reproduction}</p>
      <p>Source/lock збережені; environment і дані не bundled. Наявність артефактів не підтверджує повторне відтворення.</p>
      <details><summary>Source hashes</summary>{Object.values(m.provenance.source_hashes).map((h, n) => <Copy key={n} label={`Source ${n + 1} SHA256`} value={h} />)}</details>
    </details>
  </>;
}
function OutcomeDetails({row}: {row: StudyResult['output']['outcomes'][number]}) {
  const [open, setOpen] = useState(false), [page, setPage] = useState(0);
  return <details onToggle={e => setOpen(e.currentTarget.open)}><summary>Точні endpoints / input refs</summary>{open && <>
    <Copy label="Event UTC μs" value={row.event_time_us} /><Copy label="Available UTC μs" value={row.available_at_us} />{row.return_ratio !== null && <Copy label="Return ratio" value={row.return_ratio} />}
    {(['start', 'end'] as const).map(k => <div key={k}><strong>{k}</strong>{row[k] ? Object.entries(row[k]).map(([field, v]) => <Copy key={field} label={`${k} ${field}`} value={v} />) : <p>Endpoint недоступний</p>}</div>)}
    {row.input_refs.slice(page * 10, (page + 1) * 10).map((ref, n) => <div key={n} className="research-ref" data-testid="study-input-ref">{Object.entries(ref).map(([k, v]) => <p key={k}>{k}: <code>{v}</code></p>)}</div>)}
    {row.input_refs.length > 10 && <div className="native-pages"><button disabled={page === 0} onClick={() => setPage(n => n - 1)}>Попередні input refs</button><button disabled={(page + 1) * 10 >= row.input_refs.length} onClick={() => setPage(n => n + 1)}>Наступні input refs</button></div>}
  </>}</details>;
}
