import { useEffect, useRef, useState } from 'react';
import { ApiError, errorLabel } from '../../api/client';
import { researchAvailability, researchHistory, researchResult, type StudyResult } from '../../api/research';
import { horizon, readableUtc, studyRule, utc } from './presentation';
import { settleRead } from './read';
import { Copy } from './Copy';
import { Observations } from './Observations';
import { ResultLimits, ResultOverview } from './ResultOverview';
import { RunDetails } from './RunDetails';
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
    <div hidden={!!runId} className="research-workbench">
    <StudySetup sessionLost={sessionLost} onResult={id=>{select(id);if(id)history.retry();}} historyPanel={<section className="research-panel research-history" aria-label="Історія запусків">
    <div className="section-heading"><h3>Історія запусків</h3><button onClick={() => { if (after !== null) setCursors([null]); else history.retry(); available.retry(); }}>Оновити історію</button></div>
    <div className="research-availability">
      {available.error ? <Failure error={available.error} retry={available.retry} /> : available.data ? <p>
        {available.data.reason === 'native_store_unconfigured' ?
          'Сховище історичних даних не налаштовано. Налаштуйте його перед запуском.' :
          'Загальне покриття даних не підтверджено. Можливість запуску визначає перевірка вибраних даних і діапазону.'}
        <button onClick={goData}>До Даних</button></p> : <p role="status">Перевірка доступності…</p>}
    </div>
    {history.error ? <Failure error={history.error} retry={history.retry} /> : history.data ? <>
      {history.data.length === 0 ? <p className="research-message">{after === null ? 'Збережених досліджень ще немає.' : 'Більше записів немає.'}</p> :
        <div className="research-scroll" tabIndex={0} aria-label="Історія запусків, таблиця"><table className="research-table"><caption className="sr-only">Збережені Event Study</caption><thead><tr><th scope="col">Створено (UTC)</th><th scope="col">Результат</th></tr></thead><tbody>
          {history.data.map(row => <tr key={row.id} className={row.id === runId ? 'research-selected' : undefined}>
            <th scope="row"><time dateTime={utc(row.created_us)}>{readableUtc(row.created_us)}</time><small className="mono">{row.id.slice(0, 8)}…{row.id.slice(-4)}</small></th>
            <td><a className="research-action-link" href={href(row.id)} aria-label={`Відкрити результат запуску ${row.id}`} aria-current={row.id === runId ? 'true' : undefined} onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) { e.preventDefault(); select(row.id); } }}>Відкрити →</a>
              <details><summary>Точні дані</summary><Copy label="Run UUID" value={row.id} /><Copy label="Result ID" value={row.result_id} />
              {row.parent_id && <Copy label="Parent UUID" value={row.parent_id} />}
              <Copy label="Created UTC μs" value={row.created_us} /></details></td>
          </tr>)}
        </tbody></table></div>}
      <p className="muted research-caption">Порядок за ID · до 25 записів на сторінці.</p>
      <div className="native-pages"><button disabled={cursors.length === 1} onClick={() => setCursors(c => c.slice(0, -1))}>Попередня історія</button><span>Стор. {cursors.length}</span>
        <button disabled={history.data.length !== 25} onClick={() => { const last = history.data?.at(-1); if (last) setCursors(c => [...c, last.id]); }}>Наступна історія</button></div>
    </> : <p role="status" className="research-message">Завантаження історії…</p>}
    </section>} />
    </div>
  </section>;
}
function SavedResult({id, href, select, sessionLost}: {id: string; href: (id: string) => string; select: (id: string | null) => void; sessionLost: (error: unknown) => void}) {
  const result = useRead(signal => researchResult(id, signal), id, sessionLost);
  return <section className="research-result" aria-label="Результат Event Study" data-run-id={result.data?.record.id}>
    {result.data ? <ResultDetails value={result.data} href={href} select={select} /> : <>
      <div className="section-heading"><h2>Збережений результат</h2><button onClick={() => select(null)}>← До історії</button></div>
      {result.error ? <Failure error={result.error} retry={result.retry} /> : <p role="status">Завантаження вибраного результату…</p>}
    </>}
  </section>;
}

const views = ['statistics', 'observations'] as const;
function ResultDetails({value, href, select}: {
  value: StudyResult; href: (id: string) => string; select: (id: string | null) => void;
}) {
  const {output, record} = value;
  const {protocol} = output;
  const {bars, spec} = protocol.series;
  const {instrument} = JSON.parse(bars.dataset.identity_json);
  const start = protocol.range.start_us, end = protocol.range.end_us;
  const withDate = utc(start).slice(0,10) !== utc((BigInt(end)-1n).toString()).slice(0,10);
  const title = useRef<HTMLHeadingElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const [view, setView] = useState<(typeof views)[number]>('statistics');
  useEffect(() => { title.current?.focus(); }, []);
  function openDetails() {
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog.current?.showModal();
  }
  function activate(tab: (typeof views)[number]) {
    setView(tab);
    document.getElementById(`research-tab-${tab}`)?.focus();
  }
  return <>
    <header className="research-hero">
      <div className="research-result-top"><span>Дослідження <span aria-hidden="true">/</span> <strong>Event Study</strong></span>
        <span className="muted">Збережено <time dateTime={utc(record.created_us)}>{readableUtc(record.created_us)}</time> UTC</span>
        <button onClick={() => select(null)}>← До історії</button></div>
      <div className="research-context">
        <strong>{instrument.symbol}</strong> <span className="research-chip">{instrument.market === 'spot' ? 'Spot' : 'USD-M Perpetual'}</span>
        <span className="research-chip">Свічки {horizon(String(BigInt(bars.timeframe_s) * 1_000_000n))}</span>
        <span>{instrument.venue === 'binance' ? 'Binance' : instrument.venue} · <time dateTime={utc(start)}>{readableUtc(start)}</time> — <time dateTime={utc(end)}>{readableUtc(end)}</time> UTC</span>
        <span className="research-chart-unavailable muted">Графік цієї версії недоступний</span>
      </div>
      <h2 ref={title} tabIndex={-1}>{studyRule(spec.side)} · {instrument.symbol}</h2>
    </header>
    <div className="research-tabs">
      <div role="tablist" aria-label="Результат Event Study">
        {views.map(tab => <button type="button" key={tab} id={`research-tab-${tab}`} role="tab" aria-selected={view === tab}
          aria-controls={`research-panel-${tab}`} tabIndex={view === tab ? 0 : -1} onClick={() => setView(tab)}
          onKeyDown={e => {
            if (!['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) return;
            e.preventDefault();
            activate(e.key === 'Home' ? views[0] : e.key === 'End' ? views[1] : tab === views[0] ? views[1] : views[0]);
          }}>
          {tab === 'statistics' ? 'Статистика' : <>Спостереження <span>{output.outcomes.length}</span></>}
        </button>)}
      </div>
      <button onClick={openDetails}>Дані запуску</button>
    </div>
    <div id="research-panel-statistics" role="tabpanel" aria-labelledby="research-tab-statistics" hidden={view !== 'statistics'}>
      {view === 'statistics' && <ResultOverview value={value} openDetails={openDetails} openObservations={() => activate('observations')} />}
    </div>
    <div id="research-panel-observations" role="tabpanel" aria-labelledby="research-tab-observations" hidden={view !== 'observations'}>
      {view === 'observations' && <Observations rows={output.outcomes} quote={instrument.quote_currency} withDate={withDate} openDetails={openDetails} />}
    </div>
    <ResultLimits value={value} />
    <RunDetails value={value} href={href} select={select} dialog={dialog} onClose={() => opener.current?.focus()} />
  </>;
}
