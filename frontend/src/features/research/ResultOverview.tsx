import type { StudyResult } from '../../api/research';
import { displayTime, horizon, percentage, ratioUnits, readableUtc, reasonLabel, studyRule, utc } from './presentation';

export type Outcome = StudyResult['output']['outcomes'][number];
type Summary = StudyResult['output']['summaries'][number];
export const cohortLabel = {event: 'Після події', control: 'Задані точки', baseline: 'Систематичні точки'};
const magnitude = (units: bigint) => units < 0n ? -units : units;

export function ResultOverview({value, openDetails, openObservations}: {
  value: StudyResult; openDetails: () => void; openObservations: () => void;
}) {
  const {record, output} = value;
  const {protocol} = output;
  const {bars, spec} = protocol.series;
  const horizons = protocol.horizons_us;
  const events = output.summaries.filter(row => row.cohort === 'event');
  const controls = output.summaries.filter(row => row.cohort === 'control');
  const showControls = controls.some(row => row.anchors !== '0');
  const summaries = showControls ? output.summaries : events;
  const rows = output.outcomes;
  const evaluated = rows.filter(row => row.return_ratio !== null).length;
  const stats = (items: Summary[]) => {
    const anchorCount = items[0].anchors;
    const sample = `${items[0].eligible} / ${anchorCount}`;
    return {
      anchors: items.every(row => row.anchors === anchorCount) ? anchorCount : 'За інтервалом',
      sample: items.every(row => `${row.eligible} / ${row.anchors}` === sample) ? sample : 'За інтервалом',
    };
  };
  const eventStats = stats(events);
  const cards = [
    {label: 'Знайдено подій', value: eventStats.anchors, note: 'Окремі точки події'},
    {label: 'Оцінено подій', value: eventStats.sample, note: eventStats.sample === 'За інтервалом' ? 'Кількість у таблиці' : 'На кожному інтервалі'},
    ...(showControls ? [{label: 'Точки порівняння', value: stats(controls).sample, note: 'Оцінено · задані моменти'}] : []),
    {label: 'Вимірювання з результатом', value: `${evaluated} / ${rows.length}`, note: showControls ? 'Події та точки порівняння' : 'Вимірювання після подій'},
  ];
  const missing = summaries.filter(row => row.censored !== '0');
  const reasons = new Set(missing.flatMap(row => Object.keys(row.censored_reasons)));
  const counts = missing.map(row => `${row.censored} з ${row.anchors}`);
  const sameMissing = missing.length === events.length && missing.every(row => row.cohort === 'event') &&
    counts.every(count => count === counts[0]);
  const withDate = utc(protocol.range.start_us).slice(0,10) !== utc((BigInt(protocol.range.end_us)-1n).toString()).slice(0,10);
  const controlsText = protocol.controls_us.slice(0, 3).map(t => displayTime(t, withDate)).join(' · ');

  return <>
    <dl className="research-metrics" aria-label="Короткий підсумок">
      {cards.map(card => <div key={card.label}>
        <dt>{card.label}</dt><dd className="research-metric-value">{card.value}</dd><dd>{card.note}</dd>
      </div>)}
    </dl>
    <div className="research-stat-grid">
      <ReturnComparison horizons={horizons} summaries={summaries} showControls={showControls} />
      <section className="research-panel research-method" aria-label="Параметри запуску">
        <h3>Параметри запуску</h3>
        <dl>
          <dt>Правило</dt><dd>{studyRule(spec.side)} · вбудоване</dd>
          <dt>Свічки до / після</dt><dd className="mono">{spec.left} / {spec.right}</dd>
          <dt>Час оцінки</dt><dd>{horizons.map(horizon).join(', ')}</dd>
          <dt>Точки порівняння</dt><dd>{controlsText ? `${controlsText} UTC${protocol.controls_us.length > 3 ? ` · ще ${protocol.controls_us.length - 3}` : ''}` : 'Не задано'}</dd>
          <dt>Ціна відліку</dt><dd>Закриття після підтвердження або в заданій точці</dd>
          <dt>Версія даних</dt><dd className="mono">{bars.dataset.revision_id.slice(0,8)}…</dd>
          <dt>Збережено</dt><dd>{readableUtc(record.created_us)} UTC</dd>
        </dl>
        <button type="button" className="research-text-button" onClick={openDetails}>Точні дані запуску та джерела ›</button>
      </section>
    </div>
    {missing.length > 0 && <aside className="research-warning">
      <strong>{sameMissing ? `Недоступно ${counts[0]} подій на кожному інтервалі` : 'Частина спостережень без результату'}</strong>
      <p>{reasons.size ? Array.from(reasons).map(reasonLabel).join(' · ') : 'Кількість за кожним інтервалом наведено в таблиці.'}</p>
    </aside>}
    <EventPreview rows={rows} eventSummaries={events} horizons={horizons} withDate={withDate} openObservations={openObservations} />
  </>;
}

export function ResultLimits({value}: {value: StudyResult}) {
  const synthetic = value.manifest.provenance.synthetic;
  return <div className="research-limits">
      <strong>{synthetic ? 'Синтетичні дані · ' : ''}Описові результати</strong>
      <p>Описові зміни ціни, не торговий PnL. Середнє саме по собі не доводить торгової переваги. Остання виправлена історія, без версій «на той момент».</p>
      {value.output.protocol.series.bars.quality.profile_id === 'published-source-complete-v1' && <p>Повноту підтверджено лише для вибраного джерела та діапазону.</p>}
      {synthetic && <p>Синтетичний результат не кваліфікує реальні джерела.</p>}
    </div>;
}

function ReturnComparison({horizons, summaries, showControls}: {horizons: string[]; summaries: Summary[]; showControls: boolean}) {
  const max = summaries.reduce((largest, row) => {
    const size = row.mean_return === null ? 0n : magnitude(ratioUnits(row.mean_return));
    return size > largest ? size : largest;
  }, 0n);
  const step = max === 0n ? 0n : 10n ** BigInt((max.toString().length - 1));
  const edge = step ? (max + 2n * step - 1n) / (2n * step) * (2n * step) : 0n;
  const ticks = edge ? [-edge, -edge / 2n, 0n, edge / 2n, edge] : [0n];
  const tick = (val: bigint) => {
    const digits = magnitude(val).toString().padStart(13, '0');
    return percentage(`${val < 0n ? '-' : ''}${digits.slice(0,-12)}.${digits.slice(-12)}`);
  };
  const axisLabel = (val: bigint) => {
    const full = tick(val);
    if (full.length <= 12) return full;
    const digits = magnitude(val).toString();
    const fraction = digits.slice(1, 3).replace(/0+$/, '');
    return `${val < 0n ? '−' : '+'}${digits[0]}${fraction ? ',' + fraction : ''}e${digits.length - 11}%`;
  };
  const hasReturns = summaries.some(row => row.mean_return !== null);
  return <section className="research-panel research-comparison" aria-label="Порівняння подій і контролю">
    <h3>Середня зміна ціни, %</h3>
    <p className="muted">Від ціни закриття при підтвердженні{showControls ? ' події або в заданій точці' : ' події'}.</p>
    {!hasReturns && <p className="research-chart-empty">Немає придатних результатів для побудови графіка.</p>}
    <div className="research-scroll" tabIndex={0} aria-label="Результати за горизонтом">
      <table className="research-table research-comparison-table">
        <caption className="sr-only">Результати за горизонтом</caption>
        <colgroup><col className="compare-time" /><col className="compare-cohort" />
          {hasReturns && <col className="research-scale-cell" />}
          <col className="compare-return" /><col className="compare-count" />
        </colgroup>
        <thead><tr><th scope="col">Через</th><th scope="col">Вибірка</th>
          {hasReturns && <th scope="col" className="research-scale-cell"><span className="sr-only">Шкала зміни</span>
            <div className="research-scale" data-zero={edge === 0n} aria-hidden="true">{ticks.map(val => <span key={String(val)} title={tick(val)}>{axisLabel(val)}</span>)}</div>
          </th>}
          <th scope="col">Середнє</th><th scope="col">Оцінено</th></tr></thead>
        {horizons.map(time => {
          const rows = summaries.filter(row => row.horizon_us === time).sort((a,b) => Number(a.cohort === 'control') - Number(b.cohort === 'control'));
          return <tbody key={time}>{rows.map((row,i) => {
            const units = row.mean_return === null ? null : ratioUnits(row.mean_return);
            const left = units === null || !edge ? 5000n : ((units + edge) * 5000n / edge);
            const position = Number(left) / 100;
            return <tr key={row.cohort}>{i === 0 && <th scope="rowgroup" rowSpan={rows.length}>{horizon(time)}</th>}
              <th scope="row"><span className={`research-cohort ${row.cohort}`}>{cohortLabel[row.cohort]}</span></th>
              {hasReturns && <td className="research-scale-cell"><div className="research-track" aria-hidden="true">
                {units !== null && <>
                  <span className={`research-stem ${row.cohort}`} style={{left: `${Math.min(50, position)}%`, width: `${Math.abs(position - 50)}%`}} />
                  <span className={`research-dot ${row.cohort}`} style={{left: `${position}%`}} />
                </>}
              </div></td>}
              <td className={`research-return ${units === null || units === 0n ? '' : units < 0n ? 'loss' : 'gain'}`}>{percentage(row.mean_return)}</td>
              <td title={`${row.eligible} з ${row.anchors} враховано · ${row.censored} без результату`} className="mono">
                <span aria-hidden="true">{row.eligible} / {row.anchors}</span>
                <span className="sr-only">{row.eligible} з {row.anchors} враховано · {row.censored} без результату</span>
              </td>
            </tr>;
          })}</tbody>;
        })}
      </table>
    </div>
    <p className="research-chart-note muted">До середнього входять лише оцінені рядки. Повторні інтервали не додають нових подій.</p>
  </section>;
}

function EventPreview({rows, eventSummaries, horizons, withDate, openObservations}: {
  rows: Outcome[]; eventSummaries: Summary[]; horizons: string[]; withDate: boolean; openObservations: () => void;
}) {
  const events = rows.filter(row => row.cohort === 'event');
  if (!events.length) return null;
  const byTime = new Map<string, Outcome[]>();
  for (const row of events) {
    const group = byTime.get(row.event_time_us);
    if (group) group.push(row);
    else byTime.set(row.event_time_us, [row]);
  }
  // A strict swing has at most one event per bar. Only group if each time identifies exactly one
  // outcome per horizon with a shared confirmation and the groups agree with the persisted counts.
  const grouped = eventSummaries.every(row => Number(row.anchors) === byTime.size) &&
    Array.from(byTime.values()).every(group => group.length === horizons.length &&
      new Set(group.map(row => row.horizon_us)).size === horizons.length &&
      group.every(row => row.available_at_us === group[0].available_at_us));
  const shown = grouped ? Array.from(byTime.values()).slice(0,4) : events.slice(0,4).map(row => [row]);
  return <section className="research-panel research-preview">
    <div className="section-heading"><h3>{grouped ? `Події · ${byTime.size}` : 'Спостереження після подій'}</h3>
      <button className="research-text-button" onClick={openObservations}>Усі спостереження ({rows.length}) →</button></div>
    <div className="research-scroll" tabIndex={0} aria-label="Огляд подій">
      <table className="research-table">
        <thead><tr><th scope="col">Час події (UTC)</th><th scope="col">Відомо з (UTC)</th>
          {grouped ? horizons.map(time => <th scope="col" key={time}>Через {horizon(time)}</th>) :
            <><th scope="col">Через</th><th scope="col">Зміна ціни</th></>}
          <th scope="col">Стан</th></tr></thead>
        <tbody>{shown.map((group,i) => {
          const first = group[0];
          const reason = new Set(group.map(row => row.reason));
          return <tr key={i}>
            <th scope="row">{displayTime(first.event_time_us, withDate)}</th><td>{displayTime(first.available_at_us, withDate)}</td>
            {grouped ? horizons.map(time => <td key={time}>{percentage(group.find(row => row.horizon_us === time)!.return_ratio)}</td>) :
              <><td>{horizon(first.horizon_us)}</td><td>{percentage(first.return_ratio)}</td></>}
            <td>{reason.size === 1 ? reasonLabel(first.reason) : 'Стан залежить від інтервалу'}</td>
          </tr>;
        })}</tbody>
      </table>
    </div>
  </section>;
}
