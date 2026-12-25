import { Fragment, useContext, useId } from 'react';
import { contextStates, type Division, type HypothesisComparison, type HypothesisContext as Context } from '../../api/hypotheses';
import { candlesText, Conditions, groupNames, layerName, layerVerdict } from './hypothesisLayers';
import { points, share } from './hypothesisPresentation';
import { count } from './presentation';

/** After the main comparison: the same one for the entries divided by what the larger timeframe was. */
export function HypothesisContext({value, whole}: {value: Context; whole: HypothesisComparison}) {
  const id = useId(), conditions = useContext(Conditions), {layers, both} = value;
  const unknown = layers.some(layer => layer.groups.unknown.entries > 0);
  return <section className="research-panel hypothesis-context" aria-labelledby={id}><h3 id={id}>Чи допомагає старший таймфрейм</h3>
    {layers.map(layer => <Part key={layer.timeframe_s} name={layerName(layer, conditions)} value={layer} whole={whole} />)}
    {both && <Part name="Обидва разом" note="«Умову виконано» — виконано обидві. «Не виконано» — відомо обидві, але виконано не обидві." value={both} whole={whole} />}
    <p>Випадкові входи підібрано за годиною, а не за старшим таймфреймом. Різниця може йти від самого ринку, а не від сетапу.</p>
    {unknown && <p className="hypothesis-hint">«Невідомо» — даних старшого таймфрейму замало для відповіді. Такі входи не рахуються ні там, ні там.</p>}
    <p className="hypothesis-hint">{layers.map(layer => <Fragment key={layer.timeframe_s}>{candlesText(layer)} </Fragment>)}</p>
  </section>;
}

function Part({name, note, value, whole}: {name: string; note?: string; value: Division; whole: HypothesisComparison}) {
  const id = useId(), {groups, match_minus_other: {difference_pp, difference_ci_low_pp: low, difference_ci_high_pp: high}} = value;
  const rows = [['Усі входи', whole], ...contextStates.map(state => [groupNames[state], groups[state]])] as [string, HypothesisComparison][];
  return <div className="hypothesis-layer"><h4 id={id}>{name}</h4>
    <p className="hypothesis-verdict">{layerVerdict(value)}</p>
    {difference_pp !== null && <p className="hypothesis-difference"><span>Різниця між групами</span> <strong>{points(difference_pp)} в. п.</strong>
      {low !== null && high !== null && <> · 95% інтервал від {points(low)} до {points(high)}</>}</p>}
    {note && <p className="hypothesis-hint">{note}</p>}
    <table className="hypothesis-table hypothesis-by-years" aria-labelledby={id}><thead><tr><th scope="col">Входи</th><th scope="col">Входів</th><th scope="col">Сетап</th>
      <th scope="col">Випадкові</th><th scope="col">Різниця, в. п.</th><th scope="col">95% інтервал</th></tr></thead>
      <tbody>{rows.map(([label, {entries, compared, setup, random, difference_pp: difference, difference_ci_low_pp: from, difference_ci_high_pp: to}]) => <tr key={label}>
        <th scope="row">{label}</th><td>{count(entries)}</td>
        {[setup, random].map(({reached_share: {numerator, denominator}}, i) => <td key={i}>{share(numerator, denominator)}</td>)}
        <td>{difference === null ? '—' : points(difference)}</td>
        <td>{from !== null && to !== null ? `від ${points(from)} до ${points(to)}` : compared ? 'замало днів' : '—'}</td></tr>)}</tbody></table>
  </div>;
}
