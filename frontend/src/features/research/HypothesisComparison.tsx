import { useId } from 'react';
import { entryStates, type HypothesisComparison as Comparison } from '../../api/hypotheses';
import { entriesGenitive, exact, outcomeLabels, points, share, verdict } from './hypothesisPresentation';
import { count } from './presentation';

export const Bar = ({part, all}: {part: number; all: number}) =>
  <span className="hypothesis-bar">{part > 0 && <i style={{width: `${100 * part / all}%`}} />}</span>;

/** The main block of a result: did the setup reach its target more or less often than random entries. */
export function HypothesisComparison({value, title = 'Сетап і випадкові входи'}: {value: Comparison | null; title?: string}) {
  const id = useId();
  return <section className="research-panel hypothesis-comparison" aria-labelledby={id}><h3 id={id}>{title}</h3>
    {value && value.difference_pp !== null && <Numbers value={value} difference={value.difference_pp} />}
    <p className="hypothesis-verdict">{verdict(value)}</p>
    {value && <><p>Випадковий вхід — інша свічка тієї самої години з такою самою відстанню до цілі й стопа.</p>
      <p className="hypothesis-hint">{value.limits}</p><Details value={value} /></>}
  </section>;
}

function Numbers({value: {compared, setup, random, difference_ci_low_pp: low, difference_ci_high_pp: high}, difference}: {value: Comparison; difference: string}) {
  return <>
    <p className="muted">Частка досягнутої цілі від {entriesGenitive(compared)}</p>
    <dl className="hypothesis-shares">{([['Сетап', setup.reached_share], ['Випадкові входи', random.reached_share]] as const).map(([name, {numerator, denominator}]) =>
      <div key={name}><dt>{name}</dt><dd aria-hidden="true"><Bar part={numerator} all={denominator} /></dd><dd>{share(numerator, denominator)}</dd></div>)}</dl>
    <p className="hypothesis-difference"><span>Різниця</span> <strong>{points(difference)} в. п.</strong>
      {low !== null && high !== null && <> · 95% інтервал від {points(low)} до {points(high)}</>}</p></>;
}

function Details({value}: {value: Comparison}) {
  const {compared, entries, excluded, days, random_per_entry: each, setup, random} = value;
  const facts = [['Входів порівняно', `${count(compared)} з ${count(entries)}`],
    ['Виключено: немає відстані до стопа', count(excluded.no_stop_distance)],
    [`Виключено: менше ${each} інших свічок цієї години`, count(excluded.few_random_candles)],
    ['Днів із входами', count(days)], ['Випадкових входів на один вхід', count(each)],
    ...(value.median_target_distance === null || value.median_stop_distance === null || value.median_target_to_stop === null ? [] : [
      ['Медіана відстані до цілі, у ціні', exact(value.median_target_distance)], ['Медіана відстані до стопа, у ціні', exact(value.median_stop_distance)],
      ['Медіана «ціль / стоп»', exact(value.median_target_to_stop)]])];
  return <details className="hypothesis-details"><summary>Деталі порівняння</summary>
    <dl className="hypothesis-facts">{facts.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
    {compared > 0 && <table className="hypothesis-table hypothesis-ends"><caption>Чим завершилися входи, частки від {entriesGenitive(compared)}</caption>
      <thead><tr><th scope="col">Стан</th><th scope="col">Сетап</th><th scope="col">Випадкові входи</th></tr></thead>
      <tbody>{entryStates.map(key => <tr key={key}><th scope="row">{outcomeLabels[key].name}</th>
        {[setup, random].map(({terminal, reached_share: {denominator}}, i) => <td key={i}>{count(terminal[key])} · {share(terminal[key], denominator)}</td>)}</tr>)}</tbody></table>}
  </details>;
}
