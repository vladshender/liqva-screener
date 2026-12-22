import { useEffect, useRef, useState } from 'react';
import { specRule } from '../../api/studyRules';
import { matchesStudyRule, streamedDetail, streamedOutcomes, streamedStatistics, type StreamedDetail, type StreamedStatistics } from '../../api/streamedStudy';
import { nativeInspectorSearch } from '../../app/navigation';
import { Copy } from './Copy';
import { LoadFailure } from './LoadFailure';
import { ObservationDetails, ObservationRows } from './Observations';
import { ResultTabs } from './ResultTabs';
import { returnAxis, ReturnScale, ReturnTrack } from './ReturnTrack';
import { FxRunDetails, RunRuleDetails } from './RunDetails';
import { fxCoverageText, fxLimitations, timeframeLabels } from './fxPresentation';
import { horizon, percentage, readableUtc, reasonLabel, sharePercentage, studyRule, utc } from './presentation';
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
    !matchesStudyRule(expected.body, detail.protocol.series.spec) ||
    detail.protocol.baseline !== expected.body.baseline ||
    ('market' in expected && (detail.fx_evidence === null || detail.fx_evidence.profile.symbol !== expected.symbol ||
      !('series_family' in expected.body) || detail.fx_evidence.family !== expected.body.series_family ||
      detail.protocol.range.start_us !== expected.body.start_us || detail.protocol.range.end_us !== expected.body.end_us ||
      detail.protocol.max_delay_us !== expected.body.max_delay_us || detail.protocol.overlap !== expected.body.overlap ||
      JSON.stringify(detail.protocol.horizons_us) !== JSON.stringify(expected.body.horizons_us) ||
      JSON.stringify(detail.protocol.controls_us) !== JSON.stringify(expected.body.controls_us) ||
      (detail.protocol.path_barriers === undefined) !== (expected.body.path === undefined) ||
      (detail.protocol.path_barriers?.upper_bps ?? undefined) !== expected.body.path?.upper_bps ||
      (detail.protocol.path_barriers?.lower_bps ?? undefined) !== expected.body.path?.lower_bps)) ||
    detail.protocol_id !== expected.proof.protocol_id || detail.input_ref_id !== expected.proof.input_ref_id ||
    detail.source_record_sha256 !== expected.proof.source_record_sha256 || dataset.series_id !== expected.body.series_id ||
    dataset.revision_id !== expected.body.revision_id || dataset.manifest_sha256 !== expected.body.manifest_sha256);
  return <section className="research-result" aria-label="Результат Event Study" data-run-id={mismatched ? undefined : detail?.record.id}>
    {detail && !mismatched ? <StreamedDetails detail={detail} href={href} select={select} back={back} sessionLost={sessionLost} /> : <>
      <div className="section-heading"><h2>Збережений результат</h2><button onClick={back}>← До історії</button></div>
      {mismatched ? <p role="alert" className="error">Джерело або протокол результату відрізняються від підтверджених перед запуском.</p> :
        result.error ? <LoadFailure error={result.error} retry={result.retry} /> : <p role="status">Завантаження вибраного результату…</p>}
    </>}
  </section>;
}

function StreamedDetails({detail, href, select, back, sessionLost}: Omit<ResultProps, 'id' | 'expected'> & {detail: StreamedDetail}) {
  const {protocol, record, fx_evidence: fx} = detail;
  const statistics = useRead(signal => streamedStatistics(detail, signal),
    `${record.id}:${record.artifact_id}`, sessionLost);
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
      <div className="research-result-top"><span>Дослідження / <strong>Event Study</strong></span>
        <span className="muted">Збережено <time dateTime={utc(record.created_us)}>{readableUtc(record.created_us)}</time> UTC</span>
        <button onClick={back}>← До історії</button></div>
      <div className="research-context">
        <strong>{instrument.symbol}</strong>
        {fx ? <><span className="research-chip">FX</span>
          <span className="research-chip">Дані: {fx.family === 'fx-ticks-bid-v1' ? 'тіки (Bid)' : 'хвилинні бари MT5 (Bid)'}</span>
          <span>{readableUtc(start)} — {readableUtc(end)} UTC · свічки {timeframeLabels[bars.timeframe_s]} · оцінка через {protocol.horizons_us.map(horizon).join(', ')}</span>
        </> : <><span className="research-chip">{instrument.market === 'spot' ? 'Spot' : 'USD-M Perpetual'}</span>
        <span className="research-chip">{record.mode === 'native' ? 'Історичні криптодані' : 'Внутрішні синтетичні дані'}</span>
        <span>Binance · {readableUtc(start)} — {readableUtc(end)} UTC</span>
        <span>Свічки {horizon(String(BigInt(bars.timeframe_s) * 1_000_000n))}</span>
        </>}
        {protocol.path_barriers && <span className="research-chip">Шлях ціни{barrierText(protocol.path_barriers)}</span>}
        {protocol.baseline && <span className="research-chip">Систематичні точки</span>}
      </div>
      {fx&&<><p className="muted">{fxLimitations}</p>
        {fxCoverageText(fx,true)&&<p className="research-coverage-warning">{fxCoverageText(fx,true)}</p>}</>}
      <h2 ref={title} tabIndex={-1}>{studyRule(specRule(spec).choice(spec))} · {instrument.symbol}</h2>
      <p className="muted research-disclaimer">Описовий результат дослідження, не прибуток угод.
        {protocol.path_barriers && ' Ціна старту не є ціною виконання; ціль та інвалідація — описові мітки.'}</p>
    </header>
    <ResultTabs count={detail.outcome_count} openDetails={openDetails}
      statistics={() => <StreamedStatisticsPanel detail={detail} read={statistics} />}
      observations={<StreamedObservations detail={detail} withDate={withDate} openDetails={openDetails} sessionLost={sessionLost} />} />
    <dialog ref={dialog} className="research-dialog" aria-labelledby="run-details-title">
      <form method="dialog" className="section-heading"><h3 id="run-details-title">Дані запуску</h3><button autoFocus aria-label="Закрити дані запуску">×</button></form>
      {detail.quality_scope === 'fx-session-bar-coverage' ? <FxRunDetails detail={detail} href={href(record.id)} /> : <>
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
        <p><RunRuleDetails spec={spec} /></p>
        <p>{protocol.basis} · overlap {protocol.overlap} · delay {protocol.max_delay_us} μs · lag {bars.lag_us} μs</p>
        <Copy label="Range start μs" value={start} /><Copy label="Range end μs (exclusive)" value={end} />
        <Copy label="Horizons μs" value={protocol.horizons_us.join(', ')} />
        {protocol.controls_us.length > 0 && <Copy label="Controls UTC μs" value={protocol.controls_us.join(', ')} />}
        {protocol.path_barriers && <Copy label="Path barriers bps (upper / lower)"
          value={`${protocol.path_barriers.upper_bps ?? '—'} / ${protocol.path_barriers.lower_bps ?? '—'}`} />}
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
      </>}
    </dialog>
  </>;
}

function ReturnValue({ratio}: {ratio: string | null}) {
  return <span title={ratio ?? undefined}>{percentage(ratio)}</span>;
}

function StreamedStatisticsPanel({detail, read}: {
  detail: StreamedDetail; read: {data?: StreamedStatistics; error?: unknown; retry: () => void};
}) {
  const {data, error, retry} = read;
  // Without requested points the control group is empty by definition, so it is not a result.
  const shown = (row: {cohort: string}) => row.cohort !== 'control' || detail.protocol.controls_us.length > 0;
  const cells = data?.cells.filter(shown) ?? [];
  return <section className="research-panel">
    <h3>Описові зміни ціни</h3>
    <p className="muted">{specRule(detail.protocol.series.spec).priceNote} P25 і P75 окреслюють центральні 50% оцінених змін.</p>
    {error ? <LoadFailure error={error} retry={retry} /> : !data ? <p role="status">Завантаження статистики…</p> : <>
      <TrialStrip data={data} />
      {cells.every(cell => !cell.eligible) && <p>Немає оцінених змін ціни.</p>}
      {cells.some(cell => cell.mean_return !== null) && <MeanPlot cells={cells} />}
      <div className="research-scroll" tabIndex={0} aria-label="Підсумки Event Study">
        <table className="research-table"><thead><tr>
          {['Група', 'Горизонт', 'Усього', 'Оцінено', 'Незалежні групи', 'Не оцінено', 'Через якість даних', 'Через перетин',
            'Напрям зміни', 'Середнє · 95% інтервал', 'Медіана', 'Мін. / Макс.', 'P25 / P75'].map(label => <th key={label} scope="col">{label}</th>)}
        </tr></thead><tbody>{cells.map(cell => <tr key={cell.cohort + cell.horizon_us}>
          <th scope="row"><span className={`research-cohort ${cell.cohort}`}>{cohortLabels[cell.cohort]}</span>
            {cell.insufficient_evidence && <><br /><Insufficient /></>}</th><td>{horizon(cell.horizon_us)}</td>
          <td>{cell.anchors}</td><td>{cell.eligible}</td><td>{cell.independent_clusters}</td><td>{cell.censored}</td><td>{cell.excluded}</td><td>{cell.overlap_rejected}</td>
          <td>{([['Зростання', cell.positive], ['Падіння', cell.negative], ['Без зміни', cell.zero]] as const).map(([label, sign]) =>
            <div key={label}>{label} <span title={sign.share ?? undefined}>{sign.share === null ? `${sign.count} · Недоступно` :
              `${sign.count}/${cell.eligible} (${sharePercentage(sign.share)})`}</span></div>)}</td>
          <td className="mono"><ReturnValue ratio={cell.mean_return} />
            {cell.eligible > 0 && <Interval low={cell.mean_ci_low} high={cell.mean_ci_high}
              missing="Інтервал недоступний: менше 2 незалежних груп" />}</td>
          <td className="mono"><ReturnValue ratio={cell.median_return} /></td>
          <td className="mono"><ReturnValue ratio={cell.minimum_return} /><br /><ReturnValue ratio={cell.maximum_return} /></td>
          <td className="mono"><ReturnValue ratio={cell.p25_return} /><br /><ReturnValue ratio={cell.p75_return} /></td>
        </tr>)}</tbody></table>
      </div>
      <p className="muted">«Усього» = «Оцінено» + «Не оцінено». «Через якість даних» і «Через перетин» — частини «Не оцінено», решта причин нижче.
        Напрям зміни й розподіл рахуються лише за оціненими точками. «Незалежні групи» — точки, чиї вікна оцінки
        перетинаються, зібрані в одну групу. 95% інтервал побудовано за цими групами (bootstrap, 2000 повторів); це міра
        невизначеності середнього, а не прогноз. «Мало даних» — менше 30 незалежних груп або оцінених точок.</p>
      {data.comparisons.length > 0 && <>
        <h4>{detail.protocol.baseline ? 'Порівняння когорт' : 'Порівняння із заданими точками'}</h4>
        <p className="muted">Описова різниця середніх змін ціни між подіями й {detail.protocol.baseline ? 'точками порівняння' : 'заданими точками'}.</p>
        <ul className="research-comparisons">{data.comparisons.map(comparison => {
          const baseline = 'comparison_cohort' in comparison;
          const cohort = baseline ? 'baseline' : 'control';
          const count = baseline ? comparison.baseline_eligible : comparison.control_eligible;
          const {difference_ci_low: low, difference_ci_high: high, difference_ci_reason: reason} = comparison;
          return <li key={cohort + comparison.horizon_us}>
            {horizon(comparison.horizon_us)} · Події − {cohortLabels[cohort].toLowerCase()}{baseline ? ': ' : ' · '}
            <strong title={comparison.mean_difference}>{points(comparison.mean_difference)}</strong>
            {' '}· події n={comparison.event_eligible}, {cohortLabels[cohort].toLowerCase()} n={count}
            {comparison.insufficient_evidence && <> <Insufficient /></>}
            <Interval low={low} high={high} points missing={differenceReasons[reason ?? 'insufficient_clusters']} />
            {low !== null && high !== null && coversZero(low, high) &&
              <span className="research-interval">Інтервал охоплює 0 — підстав для висновку про різницю недостатньо.</span>}
          </li>;
        })}</ul>
      </>}
    </>}
    <details><summary>Чому не оцінено</summary>{detail.summaries.filter(shown).map(s => <p key={s.cohort + s.horizon_us} className="mono">
      {cohortLabels[s.cohort]} / {horizon(s.horizon_us)} · {Object.entries(s.censored_reasons).map(([code, count]) => `${detail.fx_evidence ? reasonLabel(code) : code} × ${count}`).join(', ') || 'немає'}
    </p>)}</details>
  </section>;
}

// Basis points to a percent with at most two decimals, exactly.
function bpsPercent(bps: string) {
  const value = BigInt(bps);
  const cents = value % 100n;
  return `${value / 100n}${cents ? ',' + String(cents).padStart(2, '0').replace(/0$/, '') : ''}%`;
}
function barrierText({upper_bps: upper, lower_bps: lower}: {upper_bps: string | null; lower_bps: string | null}) {
  const parts = [upper && `ціль +${bpsPercent(upper)}`, lower && `інвалідація −${bpsPercent(lower)}`].filter(Boolean);
  return parts.length ? ': ' + parts.join(' · ') : ': MFE/MAE';
}

const points = (ratio: string) => percentage(ratio).replace(/%$/, ' в. п.');
const sign = (ratio: string) => ratio.startsWith('-') ? -1 : /[1-9]/.test(ratio) ? 1 : 0;
const coversZero = (low: string, high: string) => sign(low) <= 0 && sign(high) >= 0;
const differenceReasons = {
  insufficient_clusters: 'Інтервал недоступний: менше 2 незалежних груп',
  resample_missing_cohort: 'Інтервал недоступний: у частині повторів бракує однієї з груп',
} as const;

function MeanPlot({cells}: {cells: StreamedStatistics['cells']}) {
  const edge = returnAxis(cells.flatMap(cell => [cell.mean_return, cell.mean_ci_low, cell.mean_ci_high]));
  // The table below exposes the exact same means, interval bounds and evidence flags.
  return <div className="research-mean-plot" aria-hidden="true">
    <strong>Середня зміна ціни</strong>
    <ReturnScale edge={edge} />
    {cells.map(cell => <div className="research-mean-row" key={cell.cohort + cell.horizon_us}>
      <span className={`research-cohort ${cell.cohort}`}>{cohortLabels[cell.cohort]} · {horizon(cell.horizon_us)}</span>
      <ReturnTrack edge={edge} cohort={cell.cohort} mean={cell.mean_return}
        interval={cell.mean_ci_low !== null && cell.mean_ci_high !== null
          ? {low: cell.mean_ci_low, high: cell.mean_ci_high, insufficient: cell.insufficient_evidence} : undefined} />
    </div>)}
  </div>;
}

function Insufficient() {
  return <span className="research-evidence" title="Менше 30 незалежних груп або оцінених точок">Мало даних</span>;
}

function Interval({low, high, missing, points: asPoints = false}: {
  low: string | null; high: string | null; missing: string; points?: boolean;
}) {
  const show = (ratio: string) => asPoints ? points(ratio) : percentage(ratio);
  return <span className="research-interval" title={low !== null && high !== null ? `${low} … ${high}` : undefined}>
    {low === null || high === null ? missing : <>95%: <span className="research-nowrap">{show(low)} … {show(high)}</span></>}
  </span>;
}

function TrialStrip({data}: {data: StreamedStatistics}) {
  const {trials_in_snapshot: family, trial_rank: rank, trials_on_revision: revision} = data;
  return <p className="research-trials">
    <strong>Дослідницький режим</strong>{' · '}
    {family === null || rank === null || revision === null ? 'Лічильник спроб недоступний для синтетичних даних.' :
      <>спроба {rank} з {family} для цього правила й версії даних · {revision} на версії даних <span className="muted">(на момент перегляду)</span>.
        {' '}Що більше спроб, то ймовірніше випадковий «гарний» результат.</>}
  </p>;
}

const PAGE_SIZE = 10;
const cohortLabels = {event: 'Події', control: 'Задані точки', baseline: 'Систематичні точки'};
const inspectorTimeframes = {'60': '1m', '300': '5m', '900': '15m', '3600': '1h', '14400': '4h', '86400': '1d'} as const;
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
  const {bars, spec} = detail.protocol.series;
  const fvg = specRule(spec).formation;
  // The streamed page decoder has already verified the contiguous window references.
  const quote = detail.fx_evidence?.profile.instrument.quote_currency ?? 'USDT';
  const chartHref = !detail.fx_evidence && fvg && active?.cohort === 'event' ? nativeInspectorSearch(bars.dataset, {
    start: active.input_refs[0].start_us, end: active.input_refs[active.input_refs.length - 1].end_us, tf: inspectorTimeframes[spec.timeframe_s],
  }) : undefined;
  // Path columns need the full width; the selected row's details go below the table.
  return <div className={detail.protocol.path_barriers ? 'research-observation-grid wide' : 'research-observation-grid'}>
    <section className="research-panel">
      <h3>Спостереження</h3>
      <p className="muted">Окремий рядок для кожної точки й інтервалу оцінки. Ціни закриття в {quote}.</p>
      {page.error ? <LoadFailure error={page.error} retry={page.retry} /> : data ?
        <ObservationRows shown={data.rows} quote={quote} withDate={withDate} selected={selected} setSelected={setSelected} fvg={fvg} /> :
        <p role="status" className="research-message">Завантаження спостережень…</p>}
      <div className="native-pages">
        <button disabled={cursors.length === 1} onClick={() => {setSelected(0);setCursors(c => c.slice(0, -1));}}>Попередні спостереження</button>
        <span aria-live="polite">{data && (data.rows.length ? `${data.offset + 1}–${data.offset + data.rows.length} з ${data.outcome_count}` : '0 записів')}</span>
        <button disabled={!next} onClick={() => {if(next){setSelected(0);setCursors(c => [...c, next]);}}}>Наступні спостереження</button>
      </div>
    </section>
    {active && <ObservationDetails key={`${cursor}:${selected}`} row={active} quote={quote} withDate={withDate}
      openDetails={openDetails} chartHref={chartHref} fx={detail.fx_evidence!==null} />}
  </div>;
}
