import { Fragment, useContext, useEffect, useRef } from 'react';
import { hypothesisDetail, hypothesisJob, type EntryTimeframe, type HypothesisDetail, type HypothesisSummary, type Outcome, type Setup } from '../../api/hypotheses';
import { TICKS } from '../../api/fxSeries';
import { Copy } from './Copy';
import { HypothesisCases } from './HypothesisCases';
import { Bar, HypothesisComparison } from './HypothesisComparison';
import { HypothesisContext } from './HypothesisContext';
import { FinalCheck, FinalComparisons, FinalOrigin, planFacts } from './HypothesisFinal';
import { HypothesisTrades, TradeContext, TradeParts, TradePath, TradeYears } from './HypothesisTrades';
import { parameterFields, planOf, timeframeLabel } from './hypothesisForm';
import { tradesHeadline } from './hypothesisTradesText';
import type { HypothesisLaunch } from './hypothesisLaunch';
import { rulesFacts, rulesText } from './hypothesisEntry';
import { candlesText, Conditions } from './hypothesisLayers';
import { CompareWith } from './HypothesisCompareWith';
import { LongLives, YearsTable } from './HypothesisYears';
import { HypothesisProblem } from './HypothesisProblem';
import { HypothesisReport } from './HypothesisReport';
import { barsToTarget, casesGenitive, directionLabel, EARLIER, FINAL_MARK, funnel, gridText, headline, lifeFacts, noCases, noLevels, outcomeLabels, outcomeNote, parameterText, planText, resultProblem, ruleName, runPeriod,
  share, shortHistory, timeframesLabel, windowsText, yearsText } from './hypothesisPresentation';
import { count, historyTime, plural, utc } from './presentation';
import { useRead } from './read';

type Actions = {back: () => void; compare: (id: string) => void; launch: HypothesisLaunch; open: (id: string) => void; toLaunch: () => void; sessionLost: (error: unknown) => void};
export function HypothesisResult({setups, id, visible, ...actions}: {setups: Setup[]; id: string; visible: boolean} & Actions) {
  const {back, sessionLost} = actions;
  const result = useRead(signal => hypothesisDetail(setups, id, signal), id, sessionLost);
  // The result carries no save time; the run with the same id does. Without an answer the line is left out.
  const saved = useRead(signal => hypothesisJob(id, signal), result.data ? id : null, sessionLost).data;
  const title = useRef<HTMLHeadingElement>(null);
  const ready = !!result.data, failed = !!result.error;
  useEffect(() => { if (visible && (ready || failed)) title.current?.focus(); }, [visible, ready, failed]);
  const savedAt = saved?.state === 'succeeded' ? <span className="hypothesis-saved">Збережено <time dateTime={utc(saved.updated_us)}>{historyTime(saved.updated_us)}</time> UTC</span> : null;
  return <section className="research-result hypothesis-result" aria-label="Результат гіпотези" data-run-id={ready ? id : undefined}>
    <div className="research-result-top"><span>Дослідження <span aria-hidden="true">/</span> <strong>Гіпотеза</strong></span>{savedAt}
      <button onClick={back}>← До історії</button></div>
    {result.data ? <Details {...actions} setups={setups} value={result.data} id={id} title={title} savedAt={savedAt} /> :
      result.error ? <section className="research-panel"><h2 ref={title} tabIndex={-1}>Результат гіпотези</h2>
        <HypothesisProblem problem={resultProblem(result.error)} act={action => action === 'history' ? back() : result.retry()} /></section> :
        <p role="status">Завантажуємо результат…</p>}
  </section>;
}

function Details({setups, value, id, title, savedAt, back, compare, launch, open, toLaunch, sessionLost}: {
  setups: Setup[]; value: HypothesisDetail; id: string; title: React.RefObject<HTMLHeadingElement | null>; savedAt: React.ReactNode;
} & Actions) {
  const {setup, request, spec, summary, source, comparison, trades, final, years, context, tradesContext, requiredContext} = value, plan = request.plan, {candidates, terminal} = summary;
  const {windows} = summary, empty = windows && noLevels(windows);
  const conditions = useContext(Conditions), rules = rulesText(request, conditions), evidence = context ?? tradesContext ?? requiredContext;
  return <>
    <header className="research-hero">
      <div className="research-context"><strong>{source.profile.symbol}</strong><span className="research-chip">FX</span>
        <span className="research-chip">{directionLabel(request.direction)}</span><span className="research-chip">{timeframesLabel(request)}</span>
        <span>{request.series_family === TICKS ? 'Тіки' : 'Хвилинні бари MT5'} · {request.years ? yearsText(request.years) : runPeriod(request)} (UTC)</span></div>
      {final && <p className="hypothesis-final-mark"><span className="research-chip">{FINAL_MARK}</span></p>}
      <h2 ref={title} tabIndex={-1}>{ruleName(setup, plan)}</h2>
      {rules && <p>{rules}</p>}
      {!setup.current && <p><span className="research-chip">{EARLIER}</span></p>}
      {final && <FinalOrigin final={final} open={open} />}
      {candidates ? <p className="hypothesis-headline">{trades ? tradesHeadline(candidates, trades) : headline(summary)}</p> : <div className="hypothesis-problem">
        <div className="hypothesis-note neutral"><strong>{noCases}</strong><p>{empty ?? 'За цей період сетап не трапився жодного разу.'}</p></div>
        <div className="study-actions"><button onClick={back}>До історії</button></div></div>}
      {windows && <p>{windowsText(windows)}</p>}
      {empty && candidates > 0 && <p>{empty}</p>}
      {lifeFacts(summary).map(([name, cases]) => <p key={name}>{name}: {count(cases)}</p>)}
      {value.historyFrom !== null && <div className="hypothesis-note neutral"><p>{shortHistory(value.historyFrom, request.start_us)}</p></div>}
      {savedAt}
      <HypothesisReport key={id} id={id} sessionLost={sessionLost} />
      {plan && !final && <CompareWith setups={setups} id={id} compare={compare} sessionLost={sessionLost} />}
    </header>
    <div className="hypothesis-result-blocks">
      {final ? <FinalComparisons setups={setups} value={value} origin={final.origin} back={back} sessionLost={sessionLost} /> :
        candidates > 0 && (trades && plan ? <HypothesisTrades value={trades} setup={setup} plan={plan} rules={request} /> : <HypothesisComparison value={comparison} />)}
      {trades && <TradeParts value={trades} />}
      {!final && <>
        {candidates > 0 && context && comparison && <HypothesisContext value={context} whole={comparison} />}
        {candidates > 0 && years && (trades ? trades.trades > 0 && <TradeYears rows={years} /> : <YearsTable rows={years} />)}
        {years && <LongLives rows={years} />}
        <FinalCheck id={id} value={value} launch={launch} open={open} toLaunch={toLaunch} sessionLost={sessionLost} /></>}
      {trades ? <>
        {tradesContext && candidates > 0 && <Section title="Старший таймфрейм"><TradeContext value={tradesContext} whole={trades} /></Section>}
        {candidates > 0 && <Section title="Шлях випадків"><TradePath setup={setup} value={value} trades={trades} /></Section>}</> : <>
      {candidates > 0 && <Funnel summary={summary} setup={setup} />}
      <Section title="Чим завершилися випадки">
        <table className="hypothesis-table hypothesis-outcomes"><thead><tr><th scope="col">Стан</th><th scope="col">Що сталося</th><th scope="col">Випадків</th><th scope="col">Частка</th></tr></thead>
          <tbody>{(Object.keys(terminal) as Outcome[]).map(key => <tr key={key}><th scope="row">{outcomeLabels[key].name}</th><td>{outcomeNote(setup, key)}</td>
            <td>{count(terminal[key]!)}</td><td>{share(terminal[key]!, candidates)}</td></tr>)}</tbody>
          <tfoot><tr><th scope="row" colSpan={2}>Усього</th><td>{count(candidates)}</td><td>{share(candidates, candidates)}</td></tr></tfoot></table>
        <p className="hypothesis-hint">Випадки можуть перетинатися в часі, тож це не окремі незалежні події.</p></Section>
      {candidates > 0 && <Section title="Час до цілі"><Bars summary={summary} entry={request.observation_tf_s} /></Section>}</>}
      {candidates > 0 && <HypothesisCases key={id} id={id} setup={setup} plan={plan} back={back} sessionLost={sessionLost} />}
      <Section title="Параметри запуску">
        {plan && <p><strong>План угоди: {planText(setup, plan)}.</strong> {planOf(setup, plan.id)?.description}</p>}
        <dl className="hypothesis-facts">{parameterFields(setup).map(field => <Fragment key={field.key}><dt>{field.label}</dt><dd>{parameterText(field, spec.parameters, request)}</dd></Fragment>)}
          {planFacts(setup, plan).map(([name, text]) => <Fragment key={name}><dt>{name}</dt><dd>{text}</dd></Fragment>)}
          {rulesFacts(request, conditions).map(([name, text]) => <Fragment key={name}><dt>{name}</dt><dd>{text}</dd></Fragment>)}</dl></Section>
      <Section title="Технічні деталі">
        <Copy label="Номер запуску" value={id} /><Copy label="Сетап" value={setup.id} />
        {plan && <Copy label="План" value={plan.id} />}
        {trades && <><Copy label="Правила угоди" value={trades.rules} /><Copy label="Профіль порівняння" value={trades.profile} /></>}
        {(['series_id', 'revision_id', 'manifest_sha256'] as const).map(key => <Copy key={key} label={key} value={source.dataset[key]} />)}
        {(['spec_id', 'source_id'] as const).map(key => <Copy key={key} label={key} value={value[key]} />)}
        {value.events_sha256 !== null && <Copy label="events_sha256" value={value.events_sha256} />}
        {evidence && <Copy label="evidence_sha256" value={evidence.evidence_sha256} />}
        {trades?.evidence_sha256 && <Copy label="trades_sha256" value={trades.evidence_sha256} />}
        <p>Подій у журналі: {count(value.event_count)}</p>
        {(years ?? [{year: null, grids: source.grids}]).flatMap(({year, grids}) => grids.map(grid => <p key={`${year}-${grid.timeframe_s}`}>
          {year === null ? gridText(grid).replace('с', 'С') : `${year}: ${gridText(grid)}`}</p>))}
        {requiredContext?.layers.map(layer => <p key={layer.timeframe_s}>{candlesText(layer)}</p>)}
        <p>Сервер {source.profile.server}</p></Section>
    </div>
    <p className="hypothesis-hint">Описовий результат на історичних даних. Не прогноз і не порада.</p>
  </>;
}

export const Section = ({title, children}: {title: string; children: React.ReactNode}) =>
  <details className="research-panel hypothesis-more"><summary>{title}</summary><div>{children}</div></details>;

function Funnel({summary, setup}: {summary: HypothesisSummary; setup: Setup}) {
  const {candidates} = summary;
  return <section className="research-panel" aria-labelledby="hypothesis-funnel"><h3 id="hypothesis-funnel">Шлях до цілі</h3>
    <p className="muted">Усі частки — від {casesGenitive(candidates)}.</p>
    <table className="hypothesis-table hypothesis-funnel"><thead><tr><th scope="col">Крок</th><td aria-hidden="true" /><th scope="col">Випадків</th><th scope="col">Частка</th><th scope="col">Далі не пішли</th></tr></thead>
      <tbody>{funnel(summary, setup).map(({step, label, cases, share: part, lost}) => <tr key={step}><th scope="row">{label}</th>
        <td aria-hidden="true"><Bar part={cases} all={candidates} /></td>
        <td>{count(cases)}</td><td>{part}</td><td>{lost === null ? '—' : count(lost)}</td></tr>)}</tbody></table></section>;
}

function Bars({summary: {bars_to_target: {observations, p25, median, p75}}, entry}: {summary: HypothesisSummary; entry: EntryTimeframe}) {
  if (p25 === null || median === null || p75 === null) return <p>Немає що рахувати: жоден випадок не досяг цілі.</p>;
  return <>
    <p className="muted">Рахуємо лише для {casesGenitive(observations)}, {plural(observations, 'який досяг', 'які досягли', 'які досягли')} цілі.</p>
    <dl className="hypothesis-facts"><dt>25% випадків — не довше ніж</dt><dd>{barsToTarget(p25, entry)}</dd><dt>50% випадків (медіана)</dt><dd>{barsToTarget(median, entry)}</dd>
      <dt>75% випадків — не довше ніж</dt><dd>{barsToTarget(p75, entry)}</dd></dl>
    <p className="hypothesis-hint">Бар — свічка {timeframeLabel(entry)}. Відлік починається з першої повної свічки після вибору цілі.</p></>;
}
