import type { Ref } from 'react';
import type { StudyResult } from '../../api/research';
import { horizon, percentage, ratioUnits, readableUtc, utc } from './presentation';

type StudyOutput = StudyResult['output'];
type Summary = StudyOutput['summaries'][number];
const cohorts = ['event', 'control'] as const;
const cohortLabel = { event: 'Події', control: 'Контроль' };
const magnitude = (units: bigint) => units < 0n ? -units : units;

export function ResultOverview({value, heading, close}: {
  value: StudyResult;
  heading: Ref<HTMLHeadingElement>;
  close: () => void;
}) {
  const {record, manifest, output} = value;
  const {protocol} = output;
  const {bars, spec} = protocol.series;
  const {instrument} = JSON.parse(bars.dataset.identity_json);
  const isHigh = spec.side === 'high';
  const period = horizon((BigInt(bars.timeframe_s) * 1_000_000n).toString());
  // The response parser guarantees one summary for each cohort/horizon pair.
  const summaries = new Map(output.summaries.map(row => [`${row.horizon_us}:${row.cohort}`, row]));
  const groups = protocol.horizons_us.map(time => ({
    time,
    rows: cohorts.map(cohort => summaries.get(`${time}:${cohort}`)!),
  }));
  const first = groups[0];
  const [events, controls] = first.rows;
  const cards = [
    {label: 'Виявлені події', value: events.anchors, note: `На горизонті ${horizon(first.time)}`},
    {label: 'Події в середньому', value: percentage(events.mean_return), note: `${events.eligible} з ${events.anchors} враховано · ${horizon(first.time)}`},
    {label: 'Контроль у середньому', value: percentage(controls.mean_return), note: `${controls.eligible} з ${controls.anchors} враховано · ${horizon(first.time)}`},
  ];
  const start = protocol.range.start_us, end = protocol.range.end_us;

  return <>
    <header className="research-hero">
      <div className="section-heading">
        <h2 ref={heading} tabIndex={-1}>{isHigh ? 'Локальні максимуми' : 'Локальні мінімуми'} · {instrument.symbol}</h2>
        <button onClick={close}>Закрити результат</button>
      </div>
      <p className="research-context">
        {instrument.market === 'spot' ? 'Spot' : 'USD-M Perpetual'} · Свічки {period} ·{' '}
        <time dateTime={utc(start)}>{readableUtc(start)}</time> — <time dateTime={utc(end)}>{readableUtc(end)}</time> UTC
      </p>
      <p className="research-description">
        {isHigh ? 'Максимум вищий за максимуми' : 'Мінімум нижчий за мінімуми'} сусідніх свічок (ліворуч — {spec.left}, праворуч — {spec.right}).
        Зміну ціни виміряно від ціни закриття, доступної після підтвердження, і зіставлено із заздалегідь заданими контрольними точками.
      </p>
      <p className="research-saved muted">Збережений запуск · <time dateTime={utc(record.created_us)}>{readableUtc(record.created_us)}</time> UTC · <span className="mono">{record.id.slice(0, 8)}</span></p>
    </header>
    <div className="research-limits">
      <strong>{manifest.provenance.synthetic ? 'Синтетичні дані · ' : ''}Описові результати</strong>
      <p>Зміна ціни, не торговий PnL. Дані в останній остаточній версії, без історичних версій «на той момент». Середні не встановлюють статистичної значущості чи торгової переваги.</p>
      {bars.quality.profile_id === 'published-source-complete-v1' && <p>Повноту підтверджено лише для вибраного джерела та діапазону.</p>}
      {manifest.provenance.synthetic && <p>Синтетичний результат не кваліфікує реальні джерела.</p>}
    </div>
    <dl className="research-metrics" aria-label="Короткий підсумок">
      {cards.map(card => <div key={card.label}>
        <dt>{card.label}</dt><dd className="research-metric-value">{card.value}</dd><dd>{card.note}</dd>
      </div>)}
    </dl>
    <ReturnComparison groups={groups} summaries={output.summaries} />
  </>;
}

function ReturnComparison({groups, summaries}: {
  groups: {time: string; rows: Summary[]}[];
  summaries: Summary[];
}) {
  const max = summaries.reduce((largest, row) => {
    const size = row.mean_return === null ? 0n : magnitude(ratioUnits(row.mean_return));
    return size > largest ? size : largest;
  }, 0n);
  const hasReturns = summaries.some(row => row.mean_return !== null);
  return <section className="research-comparison" aria-label="Порівняння подій і контролю">
    <h3>Середня зміна ціни після підтвердження</h3>
    <p className="muted">Події та контрольні точки · % від початкової ціни закриття</p>
    {hasReturns ? <div className="research-chart" aria-hidden="true">
      <div className="research-chart-axis"><span>−</span><span>0%</span><span>+</span></div>
      {groups.map(({time, rows}) => <div className="research-chart-group" key={time}>
        <span className="research-chart-horizon">{horizon(time)}</span>
        <div className="research-chart-pair">{rows.map(row => {
          const units = row.mean_return === null ? null : ratioUnits(row.mean_return);
          const width = units === null || max === 0n ? 0n : magnitude(units) * 500_000n / max;
          return <div className="research-chart-series" key={row.cohort}>
            <span>{cohortLabel[row.cohort]}</span>
            <div className="research-chart-track">
              {units !== null && <span
                className={`research-chart-bar ${row.cohort} ${units < 0n ? 'negative' : ''} ${units === 0n ? 'zero' : ''}`}
                style={units === 0n ? undefined : {width: `${width / 10_000n}.${(width % 10_000n).toString().padStart(4, '0')}%`}}
              />}
            </div>
            <span className="research-chart-value">{percentage(row.mean_return)}</span>
          </div>;
        })}</div>
      </div>)}
    </div> : <p className="research-chart-empty">Немає придатних результатів для побудови графіка.</p>}
    <div className="research-scroll" tabIndex={0} aria-label="Результати за горизонтом">
      <table className="research-table research-comparison-table">
        <caption>Результати за горизонтом</caption>
        <thead><tr><th scope="col">Горизонт</th><th scope="col">Події · середнє</th><th scope="col">Контроль · середнє</th></tr></thead>
        <tbody>{groups.map(({time, rows}) => <tr key={time}>
          <th scope="row">{horizon(time)}</th>
          {rows.map(row => <td key={row.cohort}>
            <span className="research-return">{percentage(row.mean_return)}</span>
            <span className="research-count muted">{row.eligible} з {row.anchors} враховано · {row.censored} без результату</span>
          </td>)}
        </tr>)}</tbody>
      </table>
    </div>
    <p className="research-chart-note muted">Ту саму подію можуть оцінювати на кількох горизонтах. До середнього входять лише спостереження з результатом.</p>
  </section>;
}
