import { useEffect, useRef, useState } from 'react';
import { ApiError, errorLabel } from '../../api/client';
import { researchAvailability, researchHistory, researchResult, type StudyResult } from '../../api/research';
import { horizon, percentage, readableUtc, reasonLabel, utc } from './presentation';
import { settleRead } from './read';
import { ResultOverview } from './ResultOverview';
import { StudySetup } from './StudySetup';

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
export function Research({runId, invalidRun, select, href, goData, sessionLost}: {
  runId: string | null; invalidRun: boolean; select: (id: string | null) => void; href: (id: string) => string; goData: () => void; sessionLost: (error: unknown) => void;
}) {
  const available = useRead(researchAvailability, 'availability', sessionLost);
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const after = cursors.at(-1) ?? null;
  const history = useRead(signal => researchHistory(after, signal), after ?? 'first', sessionLost);
  return <section className="research" aria-label="Збережені дослідження">
    {invalidRun ? <p className="error research-message" role="alert">Некоректний UUID запуску в посиланні. Виберіть запис з історії.</p> : runId &&
      <SavedResult key={runId} id={runId} href={href} select={select} sessionLost={sessionLost} />}
    <StudySetup sessionLost={sessionLost} onResult={id=>{select(id);if(id)history.retry();}} />
    <div className="research-availability">
      {available.error ? <Failure error={available.error} retry={available.retry} /> : available.data ? <p>
        {available.data.reason === 'native_store_unconfigured' ?
          'Native store не налаштовано. Щоб запустити нове дослідження, спочатку налаштуйте сховище даних.' :
          'Загальне покриття даних не підтверджено. Можливість запуску визначає перевірка вибраних даних і діапазону.'}
        <button onClick={goData}>До Даних</button></p> : <p role="status">Перевірка доступності…</p>}
    </div>
    <div className="section-heading"><h3>Історія запусків</h3><button onClick={() => { if (after !== null) setCursors([null]); else history.retry(); available.retry(); }}>Оновити історію</button></div>
    <p className="muted research-caption">До 25 записів на сторінці. Порядок за ідентифікатором запуску.</p>
    {history.error ? <Failure error={history.error} retry={history.retry} /> : history.data ? <>
      {history.data.length === 0 ? <p className="research-message">{after === null ? 'Збережених досліджень ще немає.' : 'Більше записів немає.'}</p> :
        <div className="research-scroll" tabIndex={0} aria-label="Історія запусків, таблиця"><table className="research-table"><caption className="sr-only">Збережені Event Study</caption><thead><tr><th scope="col">Запуск</th><th scope="col">Створено (UTC)</th><th scope="col">Ідентифікатори</th></tr></thead><tbody>
          {history.data.map(row => <tr key={row.id} className={row.id === runId ? 'research-selected' : undefined}>
            <th scope="row"><a href={href(row.id)} aria-label={`Переглянути запуск ${row.id}`} aria-current={row.id === runId ? 'true' : undefined} onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) { e.preventDefault(); select(row.id); } }}>Запуск <span className="mono">{row.id.slice(0, 8)}…{row.id.slice(-4)}</span></a>
              {row.id === runId && <span className="muted research-current">Вибрано</span>}</th>
            <td><time dateTime={utc(row.created_us)}>{readableUtc(row.created_us)}</time></td>
            <td><details><summary>Точні дані</summary><Copy label="Run UUID" value={row.id} /><Copy label="Result ID" value={row.result_id} />
              {row.parent_id && <Copy label="Parent UUID" value={row.parent_id} />}
              <Copy label="Created UTC μs" value={row.created_us} /></details></td>
          </tr>)}
        </tbody></table></div>}
      <div className="native-pages"><button disabled={cursors.length === 1} onClick={() => setCursors(c => c.slice(0, -1))}>Попередня історія</button>
        <button disabled={history.data.length !== 25} onClick={() => { const last = history.data?.at(-1); if (last) setCursors(c => [...c, last.id]); }}>Наступна історія</button></div>
    </> : <p role="status" className="research-message">Завантаження історії…</p>}
    {!runId && !invalidRun && <p className="research-message muted">Виберіть запуск, щоб переглянути збережений результат.</p>}
  </section>;
}
function SavedResult({id, href, select, sessionLost}: {id: string; href: (id: string) => string; select: (id: string | null) => void; sessionLost: (error: unknown) => void}) {
  const result = useRead(signal => researchResult(id, signal), id, sessionLost);
  return <section className="research-result" aria-label="Результат Event Study" data-run-id={result.data?.record.id}>
    {result.data ? <ResultDetails value={result.data} href={href} select={select} /> : <>
      <div className="section-heading"><h2>Збережений результат</h2><button onClick={() => select(null)}>Закрити результат</button></div>
      {result.error ? <Failure error={result.error} retry={result.retry} /> : <p role="status">Завантаження вибраного результату…</p>}
    </>}
  </section>;
}
function ResultDetails({value, href, select}: {value: StudyResult; href: (id: string) => string; select: (id: string | null) => void}) {
  const {record, output: o, manifest: m} = value, p = o.protocol, bars = p.series.bars;
  const [page, setPage] = useState(0), [cohort, setCohort] = useState<'event' | 'control'>('event');
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => { title.current?.focus(); }, []);
  const rows = o.outcomes.filter(row => row.cohort === cohort), shown = rows.slice(page * 20, (page + 1) * 20);
  return <>
    <ResultOverview value={value} heading={title} close={() => select(null)} />
    <details className="research-exact">
      <summary>Точний протокол і підсумки</summary>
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
    </details>
    <div className="section-heading research-observations"><h3>Окремі спостереження</h3><div><label htmlFor="study-cohort">Вибірка </label><select id="study-cohort" value={cohort} onChange={e => { setCohort(e.target.value as typeof cohort); setPage(0); }}><option value="event">Події</option><option value="control">Контроль</option></select></div></div>
    <div className="research-scroll" tabIndex={0} aria-label="Спостереження та причини"><table className="research-table"><caption className="sr-only">Окремі результати вибірки</caption><thead><tr><th scope="col">Час точки (UTC)</th><th scope="col">Доступно з (UTC)</th><th scope="col">Горизонт</th><th scope="col">Зміна ціни</th><th scope="col">Статус</th></tr></thead><tbody>
      {shown.map((row, i) => <tr key={cohort + (page * 20 + i)} data-testid="study-outcome"><th scope="row"><time dateTime={utc(row.event_time_us)}>{readableUtc(row.event_time_us)}</time></th><td><time dateTime={utc(row.available_at_us)}>{readableUtc(row.available_at_us)}</time></td><td>{horizon(row.horizon_us)}</td><td>{percentage(row.return_ratio)}</td><td><span>{reasonLabel(row.reason)}</span><OutcomeDetails row={row} /></td></tr>)}
    </tbody></table></div>
    {rows.length === 0 && <p className="research-message">У цій вибірці немає спостережень.</p>}
    <div className="native-pages"><button disabled={page === 0} onClick={() => setPage(n => n - 1)}>Попередні спостереження</button><span>Сторінка {page + 1} · до 20 записів</span><button disabled={(page + 1) * 20 >= rows.length} onClick={() => setPage(n => n + 1)}>Наступні спостереження</button></div>
    <details className="research-provenance"><summary>Ідентифікатори, джерела та відтворення</summary>
      {record.parent_id ? <p>Батьківський запуск <a href={href(record.parent_id)} onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) {e.preventDefault(); select(record.parent_id!);} }}>{record.parent_id}</a></p> : <p>Батьківський запуск не задано.</p>}
      <Copy label="Run UUID" value={record.id} /><Copy label="Посилання на результат" value={location.origin + location.pathname + href(record.id)} />
      <Copy label="Created UTC μs" value={record.created_us} />
      {[['Result ID', o.result_id], ['Protocol ID', o.protocol_id], ['Input ref ID', o.input_ref_id], ['Instrument ID', bars.dataset.instrument_id], ['Input manifest SHA256', bars.dataset.manifest_sha256], ['Manifest SHA256', record.manifest_sha256], ['Output SHA256', record.output_sha256], ['Source SHA256', record.source_sha256], ['Dependency lock SHA256', m.provenance.dependency_lock_sha256]].map(([label, v]) => <Copy key={label} label={label} value={v} />)}
      <p className="mono">{o.algorithm} · {o.numeric_profile}</p><p>App {m.provenance.application_version} · Python {m.provenance.python} · {m.provenance.platform}</p>
      <p>{m.provenance.quality_spec}</p><p>{m.provenance.calendar_cost_engine}</p><p>{m.provenance.reproduction}</p>
      <p>Source/lock збережені; environment і дані не bundled. Наявність артефактів не підтверджує повторне відтворення.</p>
      <details><summary>Хеші файлів джерела</summary>{Object.entries(m.provenance.source_hashes).map(([file, hash]) => <Copy key={file} label={`${file} SHA256`} value={hash} />)}</details>
    </details>
  </>;
}
function OutcomeDetails({row}: {row: StudyResult['output']['outcomes'][number]}) {
  const [open, setOpen] = useState(false), [page, setPage] = useState(0);
  return <details onToggle={e => setOpen(e.currentTarget.open)}><summary>Точні дані</summary>{open && <>
    <Copy label="Event UTC μs" value={row.event_time_us} /><Copy label="Available UTC μs" value={row.available_at_us} />{row.return_ratio !== null && <Copy label="Return ratio" value={row.return_ratio} />}
    <Copy label="Horizon μs" value={row.horizon_us} />{row.reason && <Copy label="Reason code" value={row.reason} />}
    {(['start', 'end'] as const).map(k => <div key={k}><strong>{k}</strong>{row[k] ? Object.entries(row[k]).map(([field, v]) => <Copy key={field} label={`${k} ${field}`} value={v} />) : <p>Endpoint недоступний</p>}</div>)}
    {row.input_refs.slice(page * 10, (page + 1) * 10).map((ref, n) => <div key={n} className="research-ref" data-testid="study-input-ref">{Object.entries(ref).map(([k, v]) => <p key={k}>{k}: <code>{v}</code></p>)}</div>)}
    {row.input_refs.length > 10 && <div className="native-pages"><button disabled={page === 0} onClick={() => setPage(n => n - 1)}>Попередні input refs</button><button disabled={(page + 1) * 10 >= row.input_refs.length} onClick={() => setPage(n => n + 1)}>Наступні input refs</button></div>}
  </>}</details>;
}
