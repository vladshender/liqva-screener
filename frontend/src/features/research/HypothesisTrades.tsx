import { useContext, useId } from 'react';
import { contextStates, type EntryRules, type HypothesisDetail, type Setup, type TradesContext as Context } from '../../api/hypotheses';
import { tradeEnds, type ChosenPlan, type TradeDivision, type Trades, type TradeSide } from '../../api/hypothesisTrades';
import { Answers, Meaning } from './HypothesisAnswers';
import { Bar } from './HypothesisComparison';
import { gateSteps, randomText, wayText } from './hypothesisEntry';
import { candlesText, Conditions, groupNames, layerName } from './hypothesisLayers';
import { casesGenitive, share, stepsOf } from './hypothesisPresentation';
import { answers, between, endNames, extraLabel, inPips, inR, layerAnswer, luckText, onePip, reasonText, reserve, tradeYearsText, unitsOf, yearsAgainstText } from './hypothesisTradesText';
import { count } from './presentation';

const FEW = 30;
const Facts = ({rows}: {rows: [string, string][]}) =>
  <dl className="hypothesis-facts">{rows.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>;

/** The first block of a result: two answers in plain words and what they are made of. `checks`: how many the setup has, null while it is not known. */
export function TradesAnswer({value, rules, notes, checks}: {value: Trades; rules: EntryRules; notes: string[]; checks: number | null}) {
  const id = useId(), told = answers(value), luck = luckText(told, checks), way = wayText(value);
  return <section className="research-panel hypothesis-trades" aria-labelledby={id}><h3 id={id}>Що показала історія</h3>
    {value.trades > 0 && <Meaning range={!!value.net} />}
    <Answers told={told} />
    {luck && <p>{luck}</p>}
    {typeof told === 'string' && way && <p>{way}</p>}
    {notes.length > 0 && <ul className="hypothesis-warnings">{notes.map(text => <li key={text}>{text}</li>)}</ul>}
    {value.net && value.trades > 0 && <p className="hypothesis-hint">{randomText(rules)}</p>}
  </section>;
}

/** What the numbers do not have in them. */
export function TradeLimits({value}: {value: Trades}) {
  const id = useId(), {net, nights} = value, costs = [onePip(value), reserve(value)].filter(Boolean).join(' ');
  return <section className="research-panel" aria-labelledby={id}><h3 id={id}>Межі цього результату</h3>
    <ul className="hypothesis-bounds">
      <li>{net ? 'Спред уже враховано, але це найменший спред кожної хвилини, тому справжні витрати більші.' : 'У файлі немає спреду, тому жодних витрат не враховано.'}</li>
      <li>Комісію, прослизання і своп не враховано. {costs}</li>
      <li>Угоди рахуємо окремо, навіть якщо кілька відкриті водночас. Це не рахунок.</li></ul>
    <details className="hypothesis-details"><summary>Таблиця витрат</summary>
      <CostsTable value={value} />
      <p className="hypothesis-hint">Додаткові піпси — на всю угоду: комісія й прослизання разом. {nights.nights ?
        `Угод, що лишалися на ніч: ${count(nights.trades)}, ночей разом: ${count(nights.nights)}.` : 'Жодна угода не залишалася на ніч.'}</p></details>
  </section>;
}

/** One of two results side by side: a final check and the run it came from. */
export function HypothesisTrades({value, setup, plan, rules, title}: {value: Trades; setup: Setup; plan: ChosenPlan; rules: EntryRules; title: string}) {
  const id = useId(), told = answers(value), luck = luckText(told, null), way = wayText(value), left = reserve(value);
  return <section className="research-panel hypothesis-trades" aria-labelledby={id}><h3 id={id}>{title}</h3>
    <Answers told={told} />
    {luck && <p>{luck}</p>}
    {way && <p>{way}</p>}
    {value.trades > 0 && <><CostsTable value={value} brief />{left && <p>{left}</p>}</>}
    <details className="hypothesis-details"><summary>Деталі розрахунку</summary><TradeDetails value={value} setup={setup} plan={plan} />
      <p className="hypothesis-hint">{randomText(rules)}</p></details>
  </section>;
}
export const TradeDetails = ({value, setup, plan}: {value: Trades; setup: Setup; plan: ChosenPlan}) => <Facts rows={details(value, setup, plan)} />;

const CostsTable = ({value: {gross, net}, brief = false}: {value: Trades; brief?: boolean}) =>
  <table className="hypothesis-table hypothesis-costs" aria-label="Результат за витратами"><thead><tr><th scope="col">Витрати</th><th scope="col">Середній R</th><th scope="col">Серединний R</th><th scope="col">Прибуткових</th>
    {!brief && <><th scope="col">Середня прибуткова</th><th scope="col">Середня збиткова</th><th scope="col">Найгірша</th></>}</tr></thead>
    <tbody><Costs name="До витрат" side={gross} brief={brief} />
      {net ? <Costs name="Після спреду" side={net} brief={brief} /> : <tr><th scope="row">Після спреду</th><td colSpan={brief ? 3 : 6}>немає спреду у файлі</td></tr>}
      {net?.extra_costs.slice(1).map(({pips, mean_r}) => <tr key={pips}><th scope="row">{extraLabel(pips)}</th><td>{inR(mean_r)}</td><td colSpan={brief ? 2 : 5} /></tr>)}</tbody></table>;
const Costs = ({name, side, brief}: {name: string; side: TradeSide; brief: boolean}) => <tr><th scope="row">{name}</th><td>{inR(side.mean_r)}</td><td>{inR(side.median_r)}</td>
  <td>{share(side.profitable.numerator, side.profitable.denominator)}</td>{!brief && [side.mean_win_r, side.mean_loss_r, side.worst_r].map((v, i) => <td key={i}>{inR(v)}</td>)}</tr>;

function details(value: Trades, setup: Setup, plan: ChosenPlan): [string, string][] {
  const {net, gross} = value, side = net ?? gross, after = net ? 'після спреду' : 'до витрат', none = 'немає';
  const rows: [string, string][] = [['Угод', `${count(value.trades)} з ${count(value.entries)}`],
    ...Object.entries(value.no_trade).filter(([, n]) => n > 0).map(([reason, n]): [string, string] => [`Угоди немає: ${reasonText(setup, plan, reason)}`, count(n)])];
  if (!value.trades) return rows;
  rows.push(['Медіана стопа, піпси', inPips(value.median_stop_pips)],
    [`Середній R без 1% найкращих, ${after}`, `${inR(side.without_best.mean_r)} · відкинуто ${count(side.without_best.removed)}`],
    [`Угод із невідомим кінцем, ${after}`, count(side.ends.unknown)], [`Середній R, якби «невідомо» були −1R, ${after}`, inR(side.unknown_as_loss_r)]);
  if (!net) return rows;
  const {against} = net, units = unitsOf(value).replace(/^./, first => first.toUpperCase());
  return [...rows, ['95% інтервал середнього R', between(net.mean_ci_low_r, net.mean_ci_high_r) ?? none], [`${units} із угодами`, count(net.units)],
    ['Середній R випадкових входів', inR(against.random_mean_r)], ['Сетап мінус випадкові', inR(against.difference_r)],
    ['95% інтервал різниці', between(against.difference_ci_low_r, against.difference_ci_high_r) ?? none], [`${units} у порівнянні`, count(against.units)],
    ['Порівняно угод', count(against.pairs)], ['Випадкових входів на угоду', `${value.random_at_least < value.random_per_trade ? 'до ' : ''}${count(value.random_per_trade)}`],
    [`Не порівняно: менше ${count(value.random_at_least)} можливих випадкових входів`, count(value.few_random_candles)]];
}

export function TradeEnds({value: {gross, net, trades}}: {value: Trades}) {
  const random = net?.against.random_ends;
  const cell = (part: number, all: number) => <td>{count(part)} · {share(part, all)}</td>, among = random ? tradeEnds.reduce((sum, end) => sum + random[end], 0) : 0;
  return <><table className="hypothesis-table hypothesis-ends"><thead><tr><th scope="col">Завершення</th><th scope="col">До витрат</th>{net && <><th scope="col">Після спреду</th>
      <th scope="col">Випадкові, після спреду</th></>}</tr></thead>
      <tbody>{tradeEnds.map(end => <tr key={end}><th scope="row">{endNames[end].name}<small>{endNames[end].note}</small></th>{cell(gross.ends[end], trades)}
        {net && random && <>{cell(net.ends[end], trades)}{cell(random[end], among)}</>}</tr>)}</tbody></table>
    <p className="hypothesis-hint">Стоп і ціль в одній хвилині рахуємо збитком, бо порядок усередині хвилини невідомий: {count(gross.doubtful)} до витрат{net && `, ${count(net.doubtful)} після спреду`}.</p></>;
}

export function TradeStops({value: {gross, net}}: {value: Trades}) {
  return <><table className="hypothesis-table hypothesis-by-years"><thead><tr><th scope="col">Чверть угод</th><th scope="col">Стоп, піпси</th><th scope="col">Угод</th><th scope="col">До витрат</th>
      {net && <th scope="col">Після спреду</th>}</tr></thead>
      <tbody>{gross.quarters.map((row, i) => <tr key={row.quarter}><th scope="row">{row.quarter}{row.quarter === 1 ? ' · найменші' : row.quarter === 4 ? ' · найбільші' : ''}</th>
        <td>{inPips(row.smallest_pips)}–{inPips(row.largest_pips)}</td><td>{count(row.trades)}{row.trades < FEW && ' · мало'}</td><td>{inR(row.mean_r)}</td>
        {net && <td>{inR(net.quarters[i]?.mean_r ?? null)}</td>}</tr>)}</tbody></table>
    <p className="hypothesis-hint">Лише опис. Найменший стоп, вибраний після перегляду цих чисел, — підгонка: перевірте його новим запуском на іншому періоді.</p></>;
}

/** Below a final check both are open, as they were. */
export function TradeParts({value}: {value: Trades}) {
  const ends = useId(), stops = useId();
  return !value.trades ? null : <><section className="research-panel" aria-labelledby={ends}><h3 id={ends}>Чим завершилися угоди</h3><TradeEnds value={value} /></section>
    <section className="research-panel" aria-labelledby={stops}><h3 id={stops}>За розміром стопа</h3><TradeStops value={value} /></section></>;
}

export function TradeYears({rows}: {rows: NonNullable<HypothesisDetail['years']>}) {
  const id = useId(), years = rows.flatMap(({year, trades}) => trades ? [{year, trades}] : []), all = years.map(row => row.trades), better = yearsAgainstText(all);
  return <section className="research-panel" aria-labelledby={id}><h3 id={id}>За роками</h3>
    <p>{tradeYearsText(all)}</p>
    <table className="hypothesis-table hypothesis-by-years" aria-labelledby={id}><thead><tr><th scope="col">Рік</th><th scope="col">Угод</th><th scope="col">Після спреду</th><th scope="col">Проти випадкових</th></tr></thead>
      <tbody>{years.map(({year, trades: {trades, net}}) => <tr key={year}><th scope="row">{year}</th><td>{count(trades)}</td>
        {net ? <><td>{inR(net.mean_r)}</td><td>{inR(net.against.difference_r)}</td></> : <td colSpan={2}>немає спреду у файлі</td>}</tr>)}</tbody></table>
    <details className="hypothesis-details"><summary>Діапазони за роками</summary>
      <table className="hypothesis-table hypothesis-by-years" aria-label="Діапазони за роками"><thead><tr><th scope="col">Рік</th><th scope="col">До витрат</th><th scope="col">Після спреду, діапазон</th>
        <th scope="col">Проти випадкових, діапазон</th></tr></thead>
        <tbody>{years.map(({year, trades: {trades, gross, net}}) => <tr key={year}><th scope="row">{year}</th><td>{inR(gross.mean_r)}</td>
          {net ? <><td>{trades ? between(net.mean_ci_low_r, net.mean_ci_high_r) ?? 'замало' : '—'}</td>
            <td>{net.against.pairs ? between(net.against.difference_ci_low_r, net.against.difference_ci_high_r) ?? 'замало' : '—'}</td></> : <td colSpan={2}>немає спреду у файлі</td>}</tr>)}</tbody></table>
      <p className="hypothesis-hint">{better} Середній R на угоду. Загальний результат — усі угоди разом, а не середнє за роками.</p></details>
  </section>;
}

/** The entries divided by what the larger timeframe was, all numbers after the spread. */
export function TradeContext({value, whole}: {value: Context; whole: Trades}) {
  const conditions = useContext(Conditions), {layers, both} = value;
  return <>{layers.map(layer => <Part key={layer.timeframe_s} name={layerName(layer, conditions)} value={layer} whole={whole} />)}
    {both && <Part name="Обидва разом" note="«Умову виконано» — виконано обидві. «Не виконано» — відомо обидві, але виконано не обидві." value={both} whole={whole} />}
    <p>Усі числа — після спреду. Випадкові входи підібрано за годиною, а не за старшим таймфреймом. Різниця може йти від самого ринку, а не від сетапу.</p>
    {layers.map(layer => <p key={layer.timeframe_s} className="hypothesis-hint">{candlesText(layer)}</p>)}</>;
}
function Part({name, note, value, whole}: {name: string; note?: string; value: TradeDivision; whole: Trades}) {
  const id = useId(), {difference_r, difference_ci_low_r, difference_ci_high_r} = value.match_minus_other;
  const all = {trades: whole.trades, net: whole.net && {mean_r: whole.net.mean_r, against: whole.net.against}};
  const rows = [['Усі входи', all] as const, ...contextStates.map(state => [groupNames[state], value.groups[state]] as const)];
  const range = between(difference_ci_low_r, difference_ci_high_r);
  return <div className="hypothesis-layer"><h4 id={id}>{name}</h4><p className="hypothesis-verdict">{layerAnswer(value, whole)}</p>
    {difference_r !== null && <p className="hypothesis-difference"><span>Різниця між групами</span> <strong>{inR(difference_r)}</strong>{range && ` · 95% інтервал ${range}`}</p>}
    {note && <p className="hypothesis-hint">{note}</p>}
    {whole.net && <table className="hypothesis-table hypothesis-by-years" aria-labelledby={id}><thead><tr><th scope="col">Входи</th><th scope="col">Угод</th><th scope="col">Середній R</th>
      <th scope="col">Мінус випадкові</th><th scope="col">95% інтервал</th></tr></thead>
      <tbody>{rows.map(([label, {trades, net}]) => <tr key={label}><th scope="row">{label}</th><td>{count(trades)}</td><td>{inR(net?.mean_r ?? null)}</td><td>{inR(net?.against.difference_r ?? null)}</td>
        <td>{net?.against.pairs ? between(net.against.difference_ci_low_r, net.against.difference_ci_high_r) ?? 'замало' : '—'}</td></tr>)}</tbody></table>}
  </div>;
}

/** The steps up to the entry, then the entries that became trades. */
export function TradePath({setup, value: {summary: {candidates, reached_state}}, trades}: {setup: Setup; value: Pick<HypothesisDetail, 'summary'>; trades: Trades}) {
  const steps = [...stepsOf(setup, true).map(({state, name}) => [name, reached_state[state]] as const), ['Вхід', trades.entries] as const, ...gateSteps(trades), ['Угода', trades.trades] as const];
  return <><p className="muted">Усі частки — від {casesGenitive(candidates)}.</p>
    <table className="hypothesis-table hypothesis-funnel"><thead><tr><th scope="col">Крок</th><td aria-hidden="true" /><th scope="col">Випадків</th><th scope="col">Частка</th><th scope="col">Далі не пішли</th></tr></thead>
      <tbody>{steps.map(([name, cases], i) => <tr key={name}><th scope="row">{name}</th><td aria-hidden="true"><Bar part={cases} all={candidates} /></td><td>{count(cases)}</td>
        <td>{share(cases, candidates)}</td><td>{i + 1 < steps.length ? count(cases - steps[i + 1][1]) : '—'}</td></tr>)}</tbody></table>
    <p className="hypothesis-hint">Випадки можуть перетинатися в часі, тож це не окремі незалежні події.</p></>;
}
