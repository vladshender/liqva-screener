import { useEffect, useRef, useState } from 'react';
import { researchAvailability, researchHistory, researchResult, type StudyResult } from '../../api/research';
import { streamedHistory, type StreamedDetail } from '../../api/streamedStudy';
import { timeframeLabels } from './fxPresentation';
import { historyTime, horizon, readableUtc, runParameters, studyRule, utc } from './presentation';
import { useRead } from './read';
import { Copy } from './Copy';
import { LoadFailure } from './LoadFailure';
import { Observations } from './Observations';
import { ResultLimits, ResultOverview } from './ResultOverview';
import { ResultTabs } from './ResultTabs';
import { RunDetails } from './RunDetails';
import { StreamedResult } from './StreamedResult';
import { StudySetup, type JobResult, type ResultReason } from './StudySetup';
import type { StudyFormat } from './studyIntent';

export function historyRunLabel(summary: StreamedDetail['record']['summary']) {
  if (!summary) return 'Історичні дані';
  const {symbol, timeframe_s: tf} = summary;
  const timeframe = timeframeLabels[tf] ?? `${tf} с`;
  if (summary.market === 'fx') return `FX · ${symbol} · ${timeframe} · ${summary.series_family === 'fx-ticks-bid-v1' ? 'тіки' : 'хвилинні бари MT5'}`;
  return `Crypto · ${symbol} ${summary.instrument_market === 'spot' ? 'Spot' : 'Perpetual'} · ${timeframe}`;
}

export function Research({visible, runId, runFormat, invalidRun, select, href, goData, sessionLost}: {
  visible: boolean;
  runId: string | null; runFormat: StudyFormat; invalidRun: boolean;
  select: (id: string | null, format?: StudyFormat) => void;
  href: (id: string, format?: StudyFormat) => string; goData: () => void; sessionLost: (error: unknown) => void;
}) {
  const [format, setFormat] = useState<StudyFormat>(runId ? runFormat : 'streamed');
  const [jobResult, setJobResult] = useState<JobResult>();
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const after = cursors.at(-1) ?? null;
  const available = useRead(researchAvailability, visible ? 'availability' : null, sessionLost);
  const history = useRead(async signal => {
    if (format === 'streamed') return streamedHistory(after, signal);
    const runs = await researchHistory(after, signal);
    return {runs, next_after: runs.length === 25 ? runs.at(-1)!.id : null};
  }, runId || !visible ? null : format + ':' + (after ?? 'first'), sessionLost);
  const chooseHistory = (next: StudyFormat) => { setFormat(next); setCursors([null]); };
  const onJobResult = (result: JobResult, reason: ResultReason) => {
    setJobResult(result);
    if (reason === 'explicit' || (reason === 'awaited' && !runId && visible)) {
      chooseHistory(result.format);
      select(result.id, result.format);
    }
  };
  return <section className="research" aria-label="Збережені дослідження">
    {invalidRun ? <p className="error research-message" role="alert">Некоректний UUID або формат запуску в посиланні. Виберіть запис з історії.</p> : runId &&
      (runFormat === 'streamed' ? <StreamedResult key={'streamed:' + runId} id={runId} href={id => href(id, 'streamed')}
        back={() => select(null)} select={id => select(id, 'streamed')} sessionLost={sessionLost}
        expected={jobResult?.id === runId && jobResult.format === 'streamed' ? jobResult.expected : undefined} /> :
        <SavedResult key={'legacy:' + runId} id={runId} href={href} select={select} sessionLost={sessionLost} />)}
    <div hidden={!!runId} className="research-workbench">
    <StudySetup sessionLost={sessionLost} onResult={onJobResult} historyVisible={visible && !runId} historyPanel={(capacity, market) => <section className="research-panel research-history" aria-label="Історія запусків">
    <div className="section-heading"><div><h3>Історія запусків</h3>{capacity}</div><button onClick={() => { if (after !== null) setCursors([null]); else history.retry(); available.retry(); }}>Оновити історію</button></div>
    <div className="observation-filters" role="group" aria-label="Формат історії">
      <button aria-pressed={format === 'streamed'} onClick={() => chooseHistory('streamed')}>Поточний формат</button>
      <button aria-pressed={format === 'legacy'} onClick={() => chooseHistory('legacy')}>Раніші запуски</button>
    </div>
    {market === 'crypto' && <div className="research-availability">
      {available.error ? <LoadFailure error={available.error} retry={available.retry} /> : available.data ? <p><strong>Crypto · </strong>
        {available.data.reason === 'native_store_unconfigured' ?
          'Сховище історичних даних не налаштовано. Налаштуйте його перед запуском.' :
          'Загальне покриття даних не підтверджено. Можливість запуску визначає перевірка вибраних даних і діапазону.'}
        <button onClick={goData}>До Даних</button></p> : <p role="status">Перевірка доступності…</p>}
    </div>}
    {history.error ? <LoadFailure error={history.error} retry={history.retry} /> : history.data ? <>
      {history.data.runs.length === 0 ? <p className="research-message">{after === null ? 'Збережених досліджень ще немає.' : 'Більше записів немає.'}</p> :
        <div className="research-scroll" tabIndex={0} aria-label="Історія запусків, таблиця"><table className="research-table"><caption className="sr-only">Збережені Event Study</caption><thead><tr><th scope="col">Створено (UTC)</th><th scope="col">Результат</th></tr></thead><tbody>
          {history.data.runs.map(row => <tr key={row.id}>
            <th scope="row"><time dateTime={utc(row.created_us)}>{historyTime(row.created_us)}</time></th>
            <td>{'summary' in row && <strong className="research-history-label">{historyRunLabel(row.summary)}</strong>}
              {'summary' in row && row.summary && <span className="research-history-parameters">{runParameters(row.summary)}</span>}
              {'mode' in row && row.mode === 'synthetic' && <small>Внутрішні синтетичні дані</small>}
              <div className="research-history-actions"><a className="research-action-link" href={href(row.id, format)}
                aria-label={`Відкрити результат запуску ${'summary' in row && row.summary ? `${historyRunLabel(row.summary)} · ${runParameters(row.summary)}` : row.id}`} onClick={e => {
                if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) { e.preventDefault(); select(row.id, format); }
              }}>Відкрити →</a>
              <details className="research-history-details"><summary>Точні дані</summary>
              {'result_id' in row && <small className="mono">{row.id.slice(0, 8)}…{row.id.slice(-4)}</small>}
              <Copy label="Run UUID" value={row.id} />
              {'result_id' in row ? <Copy label="Result ID" value={row.result_id} /> : <Copy label="Artifact ID" value={row.artifact_id} />}
              {row.parent_id && <Copy label="Parent UUID" value={row.parent_id} />}
              <Copy label="Created UTC μs" value={row.created_us} /></details></div></td>
          </tr>)}
        </tbody></table></div>}
      <p className="muted research-caption">До 25 записів на сторінці.</p>
      <div className="native-pages"><button disabled={cursors.length === 1} onClick={() => setCursors(c => c.slice(0, -1))}>Попередня історія</button><span>Стор. {cursors.length}</span>
        <button disabled={!history.data.next_after} onClick={() => { const next = history.data?.next_after; if (next) setCursors(c => [...c, next]); }}>Наступна історія</button></div>
    </> : !runId && <p role="status" className="research-message">Завантаження історії…</p>}
    </section>} />
    </div>
  </section>;
}

function SavedResult({id, href, select, sessionLost}: {id: string; href: (id: string) => string; select: (id: string | null) => void; sessionLost: (error: unknown) => void}) {
  const result = useRead(signal => researchResult(id, signal), id, sessionLost);
  return <section className="research-result" aria-label="Результат Event Study" data-run-id={result.data?.record.id}>
    {result.data ? <ResultDetails value={result.data} href={href} select={select} /> : <>
      <div className="section-heading"><h2>Збережений результат</h2><button onClick={() => select(null)}>← До історії</button></div>
      {result.error ? <LoadFailure error={result.error} retry={result.retry} /> : <p role="status">Завантаження вибраного результату…</p>}
    </>}
  </section>;
}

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
  useEffect(() => { title.current?.focus(); }, []);
  const openDetails = () => dialog.current?.showModal();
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
    <ResultTabs count={output.outcomes.length} openDetails={openDetails}
      statistics={openObservations => <ResultOverview value={value} openDetails={openDetails} openObservations={openObservations} />}
      observations={<Observations rows={output.outcomes} quote={instrument.quote_currency} withDate={withDate} openDetails={openDetails} />} />
    <ResultLimits value={value} />
    <RunDetails value={value} href={href} select={select} dialog={dialog} />
  </>;
}
