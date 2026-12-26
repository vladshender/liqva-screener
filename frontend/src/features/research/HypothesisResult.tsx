import { Fragment, useContext, useEffect, useRef } from 'react';
import { hypothesisDetail, hypothesisJob, hypothesisTrials, type Condition, type EntryTimeframe, type HypothesisDetail, type HypothesisSummary, type Outcome, type Setup } from '../../api/hypotheses';
import type { Trades } from '../../api/hypothesisTrades';
import { TICKS } from '../../api/fxSeries';
import { Copy } from './Copy';
import { HypothesisCases } from './HypothesisCases';
import { Bar, HypothesisComparison } from './HypothesisComparison';
import { HypothesisContext } from './HypothesisContext';
import { FinalCheck, FinalComparisons, FinalOrigin, planFacts } from './HypothesisFinal';
import { TradeContext, TradeDetails, TradeEnds, TradeLimits, TradeParts, TradePath, TradesAnswer, TradeStops, TradeYears } from './HypothesisTrades';
import { planOf, shownParameters, timeframeLabel } from './hypothesisForm';
import { DISCLAIMER, NOT_IN_R, pathShort, runLine, tradesText, warnings } from './hypothesisResultText';
import { endsShort, layerShort, tradesHeadline } from './hypothesisTradesText';
import type { HypothesisLaunch } from './hypothesisLaunch';
import { rulesFacts, rulesText, wayText } from './hypothesisEntry';
import { candlesText, Conditions, layerName } from './hypothesisLayers';
import { CompareWith } from './HypothesisCompareWith';
import { LongLives, YearLives, yearLivesTitle, YearsTable } from './HypothesisYears';
import { HypothesisNext } from './HypothesisNext';
import { BackTo, HypothesisProblem } from './HypothesisProblem';
import { HypothesisReport } from './HypothesisReport';
import { barsToTarget, casesGenitive, casesText, directionLabel, EARLIER, FINAL_MARK, funnel, gridText, headline, lifeFacts, noCases, noLevels, outcomeLabels, outcomeNote, parameterText, planText, resultProblem, ruleName, runPeriod,
  share, shortHistory, timeframesLabel, windowsText, yearsText } from './hypothesisPresentation';
import { count, LOCAL_CLOCK, localTime, plural, utc } from './presentation';
import { useRead } from './read';

type Actions = {back: () => void; showCases: (open: boolean) => void; compare: (id: string) => void; launch: HypothesisLaunch; open: (id: string) => void; toLaunch: () => void;
  repeat: (run: HypothesisDetail) => void; another: () => void; sessionLost: (error: unknown) => void};
/** The result and the page of its trades. The result stays as it was left, so the way back is to the same place. */
export function HypothesisResult({setups, id, visible, cases, ...actions}: {setups: Setup[]; id: string; visible: boolean; cases: boolean} & Actions) {
  const {back, showCases, sessionLost} = actions, place = useContext(BackTo);
  const result = useRead(signal => hypothesisDetail(setups, id, signal), id, sessionLost);
  // The result carries no save time; the run with the same id does. Without an answer the line is left out.
  const saved = useRead(signal => hypothesisJob(id, signal), result.data ? id : null, sessionLost).data;
  const title = useRef<HTMLHeadingElement>(null), row = useRef<HTMLButtonElement>(null), opener = useRef<HTMLElement | null>(null), left = useRef(false);
  const ready = !!result.data, failed = !!result.error, listed = cases && ready;
  // Focus goes back to the button that opened the trades, whatever brought the result back.
  useEffect(() => {
    if (listed) { left.current = true; return; }
    if (!visible || !ready && !failed) return;
    (left.current ? opener.current ?? row.current ?? title.current : title.current)?.focus();
    left.current = false;
  }, [visible, ready, failed, listed]);
  const toCases = (from: HTMLElement) => { opener.current = from; showCases(true); };
  const savedAt = saved?.state === 'succeeded' ? <span className="hypothesis-saved" title={LOCAL_CLOCK}>Збережено <time dateTime={utc(saved.updated_us)}>{localTime(saved.updated_us)}</time></span> : null;
  return <>{listed && <HypothesisCases id={id} value={result.data!} visible={visible} back={() => showCases(false)} history={back} sessionLost={sessionLost} />}
    <section className="research-result hypothesis-result" aria-label="Результат перевірки" data-run-id={ready ? id : undefined} hidden={listed}>
    <div className="research-result-top"><span>Перевірка сетапів <span aria-hidden="true">/</span> <strong>Результат</strong></span>{savedAt}
      <button onClick={back}>← {place}</button></div>
    {result.data ? <Details {...actions} setups={setups} value={result.data} id={id} title={title} savedAt={savedAt} savedUs={saved?.state === 'succeeded' ? saved.updated_us : null} row={row} toCases={toCases} /> :
      result.error ? <section className="research-panel"><h2 ref={title} tabIndex={-1}>Результат перевірки</h2>
        <HypothesisProblem problem={resultProblem(result.error)} act={action => action === 'history' ? back() : result.retry()} /></section> :
        <p role="status">Завантажуємо результат…</p>}
  </section></>;
}

function Details({setups, value, id, title, savedAt, savedUs, row, toCases, back, compare, launch, open, toLaunch, repeat, another, sessionLost}: {
  setups: Setup[]; value: HypothesisDetail; id: string; title: React.RefObject<HTMLHeadingElement | null>; savedAt: React.ReactNode; savedUs: string | null;
  row: React.RefObject<HTMLButtonElement | null>; toCases: (from: HTMLElement) => void;
} & Omit<Actions, 'showCases'>) {
  const {setup, request, spec, summary, source, comparison, trades, final, years, context, tradesContext, requiredContext} = value, plan = request.plan, {candidates, terminal} = summary;
  const {windows} = summary, empty = windows && noLevels(windows);
  const place = useContext(BackTo), conditions = useContext(Conditions), rules = rulesText(request, conditions), evidence = context ?? tradesContext ?? requiredContext;
  const divided = (context ?? tradesContext)?.layers.length ?? 0;
  // One read for the answers above and for the block of attempts; a final check has neither.
  const attempts = useRead(hypothesisTrials, final ? null : 'trials', sessionLost).data?.setups.find(s => s.setup === setup.id);
  const parameters = <>
    {plan && <p><strong>План угоди: {planText(setup, plan)}.</strong> {planOf(setup, plan.id)?.description}</p>}
    <dl className="hypothesis-facts">{shownParameters(setup, plan?.id ?? null).map(field => <Fragment key={field.key}><dt>{field.label}</dt><dd>{parameterText(field, spec.parameters, request)}</dd></Fragment>)}
      {planFacts(setup, plan).map(([name, text]) => <Fragment key={name}><dt>{name}</dt><dd>{text}</dd></Fragment>)}
      {rulesFacts(request, conditions).map(([name, text]) => <Fragment key={name}><dt>{name}</dt><dd>{text}</dd></Fragment>)}</dl></>;
  const technical = <>
    <Copy label="Номер запуску" value={id} />{savedUs !== null && <Copy label="Створено, UTC µs" value={savedUs} />}<Copy label="Сетап" value={setup.id} />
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
    <p>Сервер {source.profile.server}</p></>;
  const nothing = !candidates && <div className="hypothesis-problem">
    <div className="hypothesis-note neutral"><strong>{noCases}</strong><p>{empty ?? 'За цей період сетап не трапився жодного разу.'}</p></div>
    <div className="study-actions"><button onClick={back}>{place}</button></div></div>;
  const next = !final && <HypothesisNext cases={trades?.trades ? 'trades' : candidates ? 'cases' : null} comparable={!!plan} locked={launch.locked} toCases={toCases} repeat={() => repeat(value)} another={another} toLaunch={toLaunch} />;
  const report = <HypothesisReport key={id} id={id} sessionLost={sessionLost} />;
  const compareWith = plan && !final && <CompareWith setups={setups} id={id} compare={compare} sessionLost={sessionLost} />;
  const tried = !final && <FinalCheck id={id} value={value} layers={divided} variants={attempts?.variants} launch={launch} open={open} toLaunch={toLaunch} sessionLost={sessionLost} />;
  const cases = candidates > 0 && <section className="research-panel hypothesis-cases-open"><h3>{trades ? 'Угоди' : 'Випадки'}</h3>
    <span className="hypothesis-gist">{trades ? `${tradesText(trades.trades)} з ${casesGenitive(candidates)}` : casesText(candidates)}</span>
    <button ref={row} onClick={event => toCases(event.currentTarget)}>{trades ? 'Усі угоди' : 'Усі випадки'} →</button></section>;

  if (trades && plan && !final) {
    const lives = years && yearLivesTitle(years), some = trades.trades > 0, facts = lifeFacts(summary);
    return <>
      <header className="research-hero hypothesis-hero"><div>
        <h2 ref={title} tabIndex={-1}>{ruleName(setup, plan)}</h2>
        <p>{[runLine(value), rules?.replace(/(^| · )\+ /, '$1старший таймфрейм: ')].filter(Boolean).join(' · ')}</p>
        {!setup.current && <p><span className="research-chip">{EARLIER}</span></p>}
        {nothing}
        {empty && candidates > 0 && <p>{empty}</p>}
        {savedAt}</div>
        {compareWith}
      </header>
      <div className="hypothesis-result-blocks">
        {candidates > 0 && <TradesAnswer value={trades} rules={request} notes={warnings(value)} checks={attempts?.checks ?? null} />}
        <div className="hypothesis-two">{some && <TradeLimits value={trades} />}{tried}</div>
        <div className="hypothesis-two">{some && years && <TradeYears rows={years} />}{next}</div>
        {candidates > 0 && tradesContext && <Section title="Старший таймфрейм" gist={layersShort(tradesContext, trades, conditions)}><TradeContext value={tradesContext} whole={trades} /></Section>}
        {some && <Section title="Чим завершилися угоди" gist={endsShort(trades)}><TradeEnds value={trades} /></Section>}
        <Section title="Кроки: від появи сетапу до угоди" gist={pathShort(candidates, trades)}>
          {candidates > 0 && <><p>{tradesHeadline(candidates, trades)}.</p>{wayText(trades) && <p>{wayText(trades)}</p>}</>}
          {windows && <p>{windowsText(windows)}</p>}
          {candidates > 0 && <TradePath setup={setup} value={value} trades={trades} />}</Section>
        <Section title="Докладні числа" gist={['склад угод', some && 'розмір стопа', (lives || facts.length > 0) && 'пропуски даних'].filter(Boolean).join(', ')}>
          <TradeDetails value={trades} setup={setup} plan={plan} />
          {some && <><h4>За розміром стопа</h4><TradeStops value={trades} /></>}
          {facts.length > 0 && <><h4>За весь час</h4><dl className="hypothesis-facts">{facts.map(([name, found]) => <Fragment key={name}><dt>{name}</dt><dd>{count(found)}</dd></Fragment>)}</dl></>}
          {lives && <><h4>{lives}</h4><YearLives rows={years} /></>}</Section>
        {cases}
        <Section title="Параметри, звіт для агента й технічні деталі">
          {report}
          <h4>Параметри запуску</h4>{parameters}
          <dl className="hypothesis-facts"><dt>Таймфрейм</dt><dd>{timeframesLabel(setup, plan, request)}</dd><dt>Дані</dt><dd>{request.series_family === TICKS ? 'Тіки' : 'Хвилинні бари MT5'}, час UTC</dd></dl>
          <h4>Технічні деталі</h4>{technical}</Section>
      </div>
      <p className="hypothesis-hint">{DISCLAIMER}</p>
    </>;
  }
  return <>
    <header className="research-hero">
      <div className="research-context"><strong>{source.profile.symbol}</strong><span className="research-chip">FX</span>
        <span className="research-chip">{directionLabel(request.direction)}</span><span className="research-chip">{timeframesLabel(setup, plan, request)}</span>
        <span>{request.series_family === TICKS ? 'Тіки' : 'Хвилинні бари MT5'} · {request.years ? yearsText(request.years) : runPeriod(request)} (UTC)</span></div>
      {final && <p className="hypothesis-final-mark"><span className="research-chip">{FINAL_MARK}</span></p>}
      <h2 ref={title} tabIndex={-1}>{ruleName(setup, plan)}</h2>
      {rules && <p>{rules}</p>}
      {!setup.current && <p><span className="research-chip">{EARLIER}</span></p>}
      {final && <FinalOrigin final={final} open={open} />}
      {candidates > 0 && <p className="hypothesis-headline">{trades ? tradesHeadline(candidates, trades) : headline(summary)}</p>}
      {nothing}
      {windows && <p>{windowsText(windows)}</p>}
      {empty && candidates > 0 && <p>{empty}</p>}
      {lifeFacts(summary).map(([name, cases]) => <p key={name}>{name}: {count(cases)}</p>)}
      {value.historyFrom !== null && <div className="hypothesis-note neutral"><p>{shortHistory(value.historyFrom, request.start_us)}</p></div>}
      {!trades && !final && <div className="hypothesis-note neutral"><p>{NOT_IN_R}</p></div>}
      {savedAt}
      {report}
    </header>
    <div className="hypothesis-result-blocks">
      {final ? <FinalComparisons setups={setups} value={value} origin={final.origin} back={back} sessionLost={sessionLost} /> :
        candidates > 0 && <HypothesisComparison value={comparison} />}
      {trades && <TradeParts value={trades} />}
      {!final && <>
        {candidates > 0 && context && comparison && <HypothesisContext value={context} whole={comparison} />}
        {candidates > 0 && years && <YearsTable rows={years} />}
        {years && <LongLives rows={years} />}
        {tried}{next}</>}
      {trades ? <>
        {tradesContext && candidates > 0 && <Section title="Старший таймфрейм" gist={layersShort(tradesContext, trades, conditions)}><TradeContext value={tradesContext} whole={trades} /></Section>}
        {candidates > 0 && <Section title="Шлях випадків"><TradePath setup={setup} value={value} trades={trades} /></Section>}</> : <>
      {candidates > 0 && <Funnel summary={summary} setup={setup} />}
      <Section title="Чим завершилися випадки">
        <table className="hypothesis-table hypothesis-outcomes"><thead><tr><th scope="col">Стан</th><th scope="col">Що сталося</th><th scope="col">Випадків</th><th scope="col">Частка</th></tr></thead>
          <tbody>{(Object.keys(terminal) as Outcome[]).map(key => <tr key={key}><th scope="row">{outcomeLabels[key].name}</th><td>{outcomeNote(setup, key)}</td>
            <td>{count(terminal[key]!)}</td><td>{share(terminal[key]!, candidates)}</td></tr>)}</tbody>
          <tfoot><tr><th scope="row" colSpan={2}>Усього</th><td>{count(candidates)}</td><td>{share(candidates, candidates)}</td></tr></tfoot></table>
        <p className="hypothesis-hint">Випадки можуть перетинатися в часі, тож це не окремі незалежні події.</p></Section>
      {candidates > 0 && <Section title="Час до цілі"><Bars summary={summary} entry={request.observation_tf_s} /></Section>}</>}
      {cases}
      <Section title="Параметри запуску">{parameters}</Section>
      <Section title="Технічні деталі">{technical}</Section>
    </div>
    <p className="hypothesis-hint">{DISCLAIMER}</p>
  </>;
}
/** «день: допомагає · 4 год: різниці не видно»: the main question of such a run is answered before it is opened. */
const layersShort = ({layers, both}: NonNullable<HypothesisDetail['tradesContext']>, whole: Trades, conditions: Condition[]) =>
  [...layers.map(layer => `${layerName(layer, conditions)} — ${layerShort(layer, whole)}`), ...(both ? [`обидва разом — ${layerShort(both, whole)}`] : [])].join(' · ');

/** `gist` tells the main thing without opening. */
export const Section = ({title, gist, children}: {title: string; gist?: string; children: React.ReactNode}) =>
  <details className="research-panel hypothesis-more"><summary><span>{title}</span>{gist && <span className="hypothesis-gist">{gist}</span>}</summary><div>{children}</div></details>;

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
