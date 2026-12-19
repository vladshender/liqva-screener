import { useEffect, useRef, useState } from 'react';
import { streamedDetail, streamedOutcomes, type StreamedDetail } from '../../api/streamedStudy';
import { Copy } from './Copy';
import { LoadFailure } from './LoadFailure';
import { ObservationDetails, ObservationRows } from './Observations';
import { ResultTabs } from './ResultTabs';
import { horizon, readableUtc, studyRule, utc } from './presentation';
import { useRead } from './read';
import type { JobResult } from './StudySetup';

type ResultProps = {
  id: string; href: (id: string) => string; select: (id: string) => void;
  back: () => void; sessionLost: (error: unknown) => void; expected?: JobResult['expected'];
};

export function StreamedResult({id, href, select, back, sessionLost, expected}: ResultProps) {
  const result = useRead(signal => streamedDetail(id, signal), id, sessionLost);
  const detail = result.data;
  const dataset = detail?.protocol.series.bars.dataset;
  const mismatched = detail && dataset && expected && (detail.record.mode !== 'native' ||
    detail.protocol_id !== expected.proof.protocol_id || detail.input_ref_id !== expected.proof.input_ref_id ||
    detail.source_record_sha256 !== expected.proof.source_record_sha256 || dataset.series_id !== expected.body.series_id ||
    dataset.revision_id !== expected.body.revision_id || dataset.manifest_sha256 !== expected.body.manifest_sha256);
  return <section className="research-result" aria-label="Результат Event Study" data-run-id={mismatched ? undefined : detail?.record.id}>
    {detail && !mismatched ? <StreamedDetails detail={detail} href={href} select={select} back={back} sessionLost={sessionLost} /> : <>
      <div className="section-heading"><h2>Збережений результат Streamed</h2><button onClick={back}>← До історії</button></div>
      {mismatched ? <p role="alert" className="error">Джерело або протокол результату відрізняються від підтверджених перед запуском.</p> :
        result.error ? <LoadFailure error={result.error} retry={result.retry} /> : <p role="status">Завантаження вибраного результату…</p>}
    </>}
  </section>;
}

function StreamedDetails({detail, href, select, back, sessionLost}: Omit<ResultProps, 'id' | 'expected'> & {detail: StreamedDetail}) {
  const {protocol, record} = detail;
  const {bars, spec} = protocol.series;
  const {instrument} = bars.dataset;
  const {start_us: start, end_us: end} = protocol.range;
  const withDate = utc(start).slice(0, 10) !== utc((BigInt(end) - 1n).toString()).slice(0, 10);
  const title = useRef<HTMLHeadingElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { title.current?.focus(); }, []);
  const openDetails = () => dialog.current?.showModal();
  return <>
    <header className="research-hero">
      <div className="research-result-top"><span>Дослідження / <strong>Event Study · Streamed</strong></span>
        <span className="muted">Збережено <time dateTime={utc(record.created_us)}>{readableUtc(record.created_us)}</time> UTC</span>
        <button onClick={back}>← До історії</button></div>
      <div className="research-context">
        <strong>{instrument.symbol}</strong><span className="research-chip">{instrument.market === 'spot' ? 'Spot' : 'USD-M Perpetual'}</span>
        <span className="research-chip">{record.mode === 'native' ? 'Native Crypto' : 'Внутрішні синтетичні дані'}</span>
        <span>Binance · {readableUtc(start)} — {readableUtc(end)} UTC</span>
        <span>Свічки {horizon(String(BigInt(bars.timeframe_s) * 1_000_000n))}</span>
      </div>
      <h2 ref={title} tabIndex={-1}>{studyRule(spec.side)} · {instrument.symbol}</h2>
    </header>
    <ResultTabs count={detail.outcome_count} openDetails={openDetails}
      statistics={() => <section className="research-panel">
        <h3>Описові зміни ціни</h3>
        <p className="muted">Зміна ціни між закриттями свічок. PnL і торгову перевагу цей розрахунок не оцінює.</p>
        <div className="research-scroll" tabIndex={0} aria-label="Підсумки Event Study">
          <table className="research-table"><thead><tr>
            {['Група', 'Горизонт', 'Точки', 'Оцінено', 'Цензуровано', 'Виключено', 'Перетини', 'Середня зміна (ratio)'].map(label => <th key={label} scope="col">{label}</th>)}
          </tr></thead><tbody>{detail.summaries.map(s => <tr key={s.cohort + s.horizon_us}>
            <th scope="row">{s.cohort === 'event' ? 'Події' : 'Задані точки'}</th><td>{horizon(s.horizon_us)}</td>
            <td>{s.anchors}</td><td>{s.eligible}</td><td>{s.censored}</td><td>{s.excluded}</td><td>{s.overlap_rejected}</td>
            <td className="mono">{s.mean_return ?? 'Недоступно'}</td>
          </tr>)}</tbody></table>
        </div>
        <p className="muted">Середнє розраховане за оціненими точками. Виключені точки та відхилені перетини входять до цензурованих.</p>
        <details><summary>Причини цензурування</summary>{detail.summaries.map(s => <p key={s.cohort + s.horizon_us} className="mono">
          {s.cohort} / {s.horizon_us} μs · {Object.entries(s.censored_reasons).map(([code, count]) => `${code} × ${count}`).join(', ') || 'немає'}
        </p>)}</details>
      </section>}
      observations={<StreamedObservations detail={detail} withDate={withDate} openDetails={openDetails} sessionLost={sessionLost} />} />
    <dialog ref={dialog} className="research-dialog" aria-labelledby="run-details-title">
      <form method="dialog" className="section-heading"><h3 id="run-details-title">Дані запуску</h3><button autoFocus aria-label="Закрити дані запуску">×</button></form>
      <Copy label="Run UUID" value={record.id} />
      <Copy label="Посилання на результат" value={location.origin + location.pathname + href(record.id)} />
      <Copy label="Revision" value={bars.dataset.revision_id} />
      {record.parent_id && <p>Батьківський запуск <a href={href(record.parent_id)} onClick={e => {
        if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) {e.preventDefault();select(record.parent_id!);}
      }}>{record.parent_id}</a></p>}
      <p>{detail.quality_scope} · {detail.availability}</p>
      {record.mode === 'native' && <p className="muted">Повнота опублікованого джерела в межах вибірки. Використано останню виправлену історію.</p>}
      <details className="research-exact"><summary>Точний протокол і якість</summary>
        <p>{detail.algorithm} · {detail.numeric_profile}</p>
        <p>{spec.algorithm} · {spec.side} · {spec.timeframe_s} с · вікно {spec.left} / {spec.right}</p>
        <p>{protocol.basis} · overlap {protocol.overlap} · delay {protocol.max_delay_us} μs · lag {bars.lag_us} μs</p>
        <Copy label="Range start μs" value={start} /><Copy label="Range end μs (exclusive)" value={end} />
        <Copy label="Horizons μs" value={protocol.horizons_us.join(', ')} />
        {protocol.controls_us.length > 0 && <Copy label="Controls UTC μs" value={protocol.controls_us.join(', ')} />}
        <p>{bars.quality.profile_id}</p>
        <details><summary>Межі підтвердження якості ({bars.quality.spans.length})</summary>
          {bars.quality.spans.map(span => <p className="mono" key={span.range.start_us}>
            {span.range.start_us}–{span.range.end_us} μs · {span.coverage} · {span.evidence_id}
          </p>)}
        </details>
      </details>
      <details className="research-exact"><summary>Ідентифікатори та SHA-256</summary>
        {[
          ['Created UTC μs', record.created_us], ['Series ID', bars.dataset.series_id],
          ['Instrument ID', bars.dataset.instrument_id], ['Bar config ID', bars.config_id],
          ['Input manifest SHA256', bars.dataset.manifest_sha256], ['Source record SHA256', detail.source_record_sha256],
          ['Prepared bars SHA256', detail.prepared_bars_sha256], ['Protocol ID', detail.protocol_id], ['Input ref ID', detail.input_ref_id],
          ['Artifact ID', record.artifact_id], ['Artifact manifest SHA256', record.artifact_manifest_sha256],
          ['Artifact content SHA256', record.artifact_content_sha256],
        ].map(([label, value]) => value && <Copy key={label} label={label!} value={value} />)}
      </details>
    </dialog>
  </>;
}

const PAGE_SIZE = 10;
function StreamedObservations({detail, withDate, openDetails, sessionLost}: {
  detail: StreamedDetail; withDate: boolean; openDetails: () => void; sessionLost: (error: unknown) => void;
}) {
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const [selected, setSelected] = useState(0);
  const cursor = cursors.at(-1) ?? null;
  const page = useRead(signal => streamedOutcomes(detail, cursor, PAGE_SIZE, signal),
    detail.record.artifact_id + ':' + (cursor ?? 'first'), sessionLost);
  const data = page.data;
  const active = data?.rows[selected];
  const next = data?.next_cursor;
  return <div className="research-observation-grid">
    <section className="research-panel">
      <h3>Спостереження</h3>
      <p className="muted">Окремий рядок для кожної точки й інтервалу оцінки. Ціни закриття в USDT.</p>
      {page.error ? <LoadFailure error={page.error} retry={page.retry} /> : data ?
        <ObservationRows shown={data.rows} quote="USDT" withDate={withDate} selected={selected} setSelected={setSelected} /> :
        <p role="status" className="research-message">Завантаження спостережень…</p>}
      <div className="native-pages">
        <button disabled={cursors.length === 1} onClick={() => {setSelected(0);setCursors(c => c.slice(0, -1));}}>Попередні спостереження</button>
        <span aria-live="polite">{data && (data.rows.length ? `${data.offset + 1}–${data.offset + data.rows.length} з ${data.outcome_count}` : '0 записів')}</span>
        <button disabled={!next} onClick={() => {if(next){setSelected(0);setCursors(c => [...c, next]);}}}>Наступні спостереження</button>
      </div>
    </section>
    {active && <ObservationDetails key={`${cursor}:${selected}`} row={active} quote="USDT" withDate={withDate} openDetails={openDetails} />}
  </div>;
}
