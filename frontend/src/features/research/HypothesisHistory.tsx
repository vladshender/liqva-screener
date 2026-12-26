import { useContext, useEffect, useRef, useState, type MouseEvent } from 'react';
import { hypothesisHistory, hypothesisTrials, type HypothesisRow, type Setup, type Trials } from '../../api/hypotheses';
import { Copy } from './Copy';
import { HypothesisProblem } from './HypothesisProblem';
import { changedParameters, changedPlan } from './hypothesisForm';
import { tradesSummary } from './hypothesisTradesText';
import { rulesText } from './hypothesisEntry';
import { Conditions } from './hypothesisLayers';
import { damagedRun, EARLIER, historyProblem, ruleName, runPeriod, runTitle, savedSummary, formationName, setupTrials, sourceName, trialsLine, unknownSetup, yearsShort, yearsText } from './hypothesisPresentation';
import { historyTime, utc } from './presentation';
import { useRead } from './read';

export const hypothesisHref = (id: string, compare?: string) => '?' + new URLSearchParams({view: 'research', tab: 'hypothesis', hypothesis_run: id, ...(compare ? {hypothesis_compare: compare} : {})});

export const RUNS_HREF = '?' + new URLSearchParams({view: 'research', tab: 'hypothesis', hypothesis_view: 'runs'});
/** Opens in place; with a modifier key it stays an ordinary link. */
export const plainClick = (act: () => void) => (e: MouseEvent) => {
  if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) { e.preventDefault(); act(); }
};
export const NothingSaved = () => <p><strong>Збережених запусків ще немає.</strong><br />Тут з’являться лише завершені запуски.</p>;

/** `version` grows with every saved run; `returnTo` is the run the user has just come back from. */
export function HypothesisHistory({setups, visible, version, returnTo, open, toForm, sessionLost}: {
  setups: Setup[]; visible: boolean; version: number; returnTo: string | null; open: (id: string) => void; toForm: () => void; sessionLost: (error: unknown) => void;
}) {
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const after = cursors.at(-1) ?? null;
  const history = useRead(signal => hypothesisHistory(setups, after, signal), visible ? `${version}:${after ?? 'first'}` : null, sessionLost);
  const trials = useRead(hypothesisTrials, visible ? String(version) : null, sessionLost);
  const first = () => { trials.retry(); if (after === null) history.retry(); else setCursors([null]); };
  const list = useRef<HTMLUListElement>(null), heading = useRef<HTMLHeadingElement>(null), focused = useRef<string | null>(null);
  const read = !!history.data || !!history.error;
  useEffect(() => { focused.current = null; }, [returnTo, visible]);
  useEffect(() => {
    const target = returnTo ?? 'heading';
    if (!visible || !read || focused.current === target) return;
    focused.current = target;
    (list.current?.querySelector<HTMLElement>(`[data-run-id="${target}"] a`) ?? heading.current)?.focus();
  }, [read, returnTo, visible]);
  const runs = history.data?.runs;
  return <section className="research-panel research-history hypothesis-history" aria-label="Усі запуски">
    <div className="section-heading"><h3 ref={heading} tabIndex={-1}>Збережені запуски</h3><div className="study-actions"><button onClick={toForm}>← До нової перевірки</button><button onClick={first}>Оновити</button></div></div>
    {trials.error ? <p className="hypothesis-hint">Кількість перевірок прочитати не вдалося.</p> : trials.data && <Tried setups={setups} value={trials.data} />}
    {history.error ? <HypothesisProblem problem={historyProblem(history.error)} act={action => action === 'first-page' ? first() : history.retry()} /> :
      !runs ? <p role="status">Завантажуємо запуски…</p> : runs.length === 0 ? after === null ?
        <NothingSaved /> :
        <p>Більше записів немає.</p> :
        <ul ref={list}>{runs.map(row => <Row key={row.id} row={row} open={open} />)}</ul>}
    {(cursors.length > 1 || history.data?.next_after) && <div className="native-pages">
      <button disabled={cursors.length === 1} onClick={() => setCursors(c => c.slice(0, -1))}>← Попередні</button><span>Стор. {cursors.length}</span>
      <button disabled={!history.data?.next_after} onClick={() => { const next = history.data?.next_after; if (next) setCursors(c => [...c, next]); }}>Наступні →</button></div>}
    {!!runs?.length && <p className="hypothesis-hint">Спершу нові · до 25 записів на сторінці · час UTC</p>}
  </section>;
}

/** Several checks find a difference by chance alone, so their number stands above the results. */
function Tried({setups, value: {setups: each, total}}: {setups: Setup[]; value: Trials}) {
  if (total.checks + total.finals + total.unreadable === 0) return null;
  return <div className="hypothesis-trials"><p>{trialsLine(total)}</p>
    <details className="hypothesis-details"><summary>За сетапами</summary>
      <dl>{each.filter(tried => tried.checks + tried.finals > 0 || setups.find(s => s.id === tried.setup)?.current).map(tried => <div key={tried.setup}><dt>{formationName(setups, tried.setup)}</dt><dd>{setupTrials(tried)}</dd></div>)}</dl>
      {total.unreadable > 0 && <p>Пошкоджені результати не враховано: {total.unreadable}</p>}
      <p>Навіть якщо сетап нічого не дає, приблизно 1 перевірка з 20 випадково покаже різницю.</p>
      <p className="hypothesis-hint">Враховано лише запуски, збережені в цьому застосунку.</p></details></div>;
}

/** `compared` is the open run this row is offered to be compared with; without it the row opens its own result. */
export function Row({row: {id, created_us, overview, unknown}, open, compared}: {row: HypothesisRow; open: (id: string) => void; compared?: string}) {
  const name = overview ? ruleName(overview.setup, overview.plan) : unknown ?? damagedRun.name;
  const changed = overview && [changedParameters(overview.setup, overview, overview.parameters), changedPlan(overview.setup, overview.plan)].filter(Boolean).join(' · ');
  const rules = rulesText(overview ?? {}, useContext(Conditions));
  return <li data-run-id={id}>
    <strong>{name}</strong>{overview?.final && <> <span className="research-chip">Фінальна</span></>}
    {overview && !overview.setup.current && <p className="hypothesis-hint">{EARLIER}</p>}
    {overview ? <><p>{runTitle(overview.symbol, overview)}</p>{rules && <p>{rules}</p>}<p>{runPeriod(overview)} · {sourceName(overview)}</p></> :
      <p className="hypothesis-damaged">{unknown ? unknownSetup : damagedRun.text}.</p>}
    {changed && <p>Змінено: {changed}</p>}
    {overview && <p className="hypothesis-saved-summary">{overview.trades ? tradesSummary(overview.trades) : savedSummary(overview)}</p>}
    <div className="hypothesis-row-actions">
      <time dateTime={utc(created_us)}>{historyTime(created_us)}</time>
      <details className="hypothesis-details"><summary>Точні дані</summary><div>
        <Copy label="Номер запуску" value={id} /><Copy label="Створено, UTC µs" value={created_us} />
        {overview?.years && yearsText(overview.years) !== yearsShort(overview.years) && <p>Роки: {yearsText(overview.years)}</p>}
        {overview && <p className="hypothesis-hint">Решта — у «Технічних деталях» результату.</p>}</div></details>
      {overview && <a className="research-action-link" href={compared ? hypothesisHref(compared, id) : hypothesisHref(id)}
        aria-label={`${compared ? 'Порівняти з' : 'Відкрити результат'}: ${[overview.final && 'фінальна перевірка', name, !overview.setup.current && EARLIER, runTitle(overview.symbol, overview), rules, runPeriod(overview), changed && `змінено: ${changed}`, historyTime(created_us)].filter(Boolean).join(', ')}`}
        onClick={plainClick(() => open(id))}>{compared ? 'Порівняти →' : 'Відкрити →'}</a>}
    </div></li>;
}
