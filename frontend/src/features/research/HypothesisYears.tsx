import { Fragment, type Ref } from 'react';
import { yearRange, type HypothesisComparison, type HypothesisDetail, type LoadedYear } from '../../api/hypotheses';
import { lifeFacts, points, share, shortHistory, windowsText, yearsVerdict } from './hypothesisPresentation';
import { count } from './presentation';

/** The calendar years of one series: a press adds or removes a year. */
export function YearsField({years, chosen, problem, choose, first}: {
  years: LoadedYear[]; chosen: number[]; problem: string | null; choose: (years: number[] | null) => void; first: Ref<HTMLButtonElement>;
}) {
  const open = years.filter(y => !y.reserved);
  const toggle = (year: number) => choose(chosen.includes(year) ? chosen.filter(y => y !== year) : [...chosen, year].sort((a, b) => a - b));
  return <div className="hypothesis-years" role="group" aria-label="Роки" aria-describedby="hypothesis-years-note">
    <div className="hypothesis-years-head"><span>Вибрано {count(chosen.length)} з {count(open.length)}</span>
      <button type="button" onClick={() => choose(null)}>Усі</button>
      <button type="button" disabled={!chosen.length} onClick={() => choose([])}>Жодного</button></div>
    <div className="hypothesis-year-grid">{years.map(({year, whole, reserved}) => <button type="button" key={year} ref={year === open[0]?.year ? first : undefined}
      aria-pressed={chosen.includes(year)} disabled={reserved} aria-label={whole || reserved ? undefined : `${year}, завантажено частково`}
      onClick={() => toggle(year)}>{year}{!whole && !reserved && '*'}</button>)}</div>
    <div id="hypothesis-years-note">
      {problem && <p className="study-field-error">{problem}</p>}
      {open.some(y => !y.whole) && <p className="hypothesis-hint">* Рік завантажено частково. Якщо в році менше 90% повних свічок, запуск зупиниться ще до розрахунку.</p>}
      <p className="hypothesis-hint">Кожен рік рахується окремо, з 1 січня до 31 грудня, 22:00 UTC.</p></div>
  </div>;
}

/** Below the total: the same comparison for every year. */
export function YearsTable({rows: years}: {rows: NonNullable<HypothesisDetail['years']>}) {
  const rows = years.filter((row): row is typeof row & {comparison: HypothesisComparison} => row.comparison !== null);
  return <section className="research-panel" aria-labelledby="hypothesis-by-years"><h3 id="hypothesis-by-years">За роками</h3>
    <p className="hypothesis-years-verdict">{yearsVerdict(rows)}</p>
    <table className="hypothesis-table hypothesis-by-years"><thead><tr><th scope="col">Рік</th><th scope="col">Входів</th><th scope="col">Сетап</th>
      <th scope="col">Випадкові</th><th scope="col">Різниця, в. п.</th><th scope="col">95% інтервал</th></tr></thead>
      <tbody>{rows.map(({year, comparison: {compared, setup, random, difference_pp, difference_ci_low_pp: low, difference_ci_high_pp: high}}) => <tr key={year}>
        <th scope="row">{year}</th><td>{count(compared)}</td>
        {[setup, random].map(({reached_share: {numerator, denominator}}, i) => <td key={i}>{share(numerator, denominator)}</td>)}
        <td>{difference_pp === null ? '—' : points(difference_pp)}</td>
        <td>{low !== null && high !== null ? `від ${points(low)} до ${points(high)}` : compared ? 'замало днів' : '—'}</td></tr>)}</tbody></table>
    <p className="hypothesis-hint">{rows[0].summary.long ? 'Випадок, що чекав на вхід, переходить у наступний вибраний рік і в загальному підсумку рахується один раз. ' +
      'Відкритий на кінець року вхід рахується як «Обірвано».' : 'Випадок, не завершений до кінця року, у наступний рік не переходить і рахується як «Обірвано».'}</p>
  </section>;
}

type Rows = NonNullable<HypothesisDetail['years']>;
const toldYears = (rows: Rows) => rows.filter(row => lifeFacts(row.summary).length || row.historyFrom !== null || row.summary.windows);
/** Null when no year has anything to say. */
export const yearLivesTitle = (rows: Rows) => { const told = toldYears(rows); return !told.length ? null :
  told.some(row => row.summary.windows) ? 'Години рівня, переходи між роками та пропуски' : 'Переходи між роками та пропуски'; };
/** What each year took from the time before it; years with nothing to say are left out. */
export const YearLives = ({rows}: {rows: Rows}) => <dl className="hypothesis-facts">{toldYears(rows).map(row => <Fragment key={row.year}><dt>{row.year}</dt><dd>
  {row.summary.windows && <p>{windowsText(row.summary.windows)}</p>}
  {lifeFacts(row.summary).map(([name, cases]) => <p key={name}>{name}: {count(cases)}</p>)}
  {row.historyFrom !== null && <p>{shortHistory(row.historyFrom, String(yearRange(row.year).start))}</p>}</dd></Fragment>)}</dl>;
/** The same as a block of its own, for a run without a result in R. */
export function LongLives({rows}: {rows: Rows}) {
  const title = yearLivesTitle(rows);
  return title && <details className="research-panel hypothesis-more"><summary><span>{title}</span></summary><div><YearLives rows={rows} /></div></details>;
}
