import { useContext, useEffect, useId, useRef, useState, type MouseEvent, type ReactNode, type RefObject } from 'react';
import { HISTORY_PAGE, hypothesisRuns, hypothesisRunsGroups, hypothesisTrials, type Condition, type HypothesisRow, type RunsFilter, type RunsGroups, type RunsResult, type Setup, type Trials } from '../../api/hypotheses';
import { Copy } from './Copy';
import { HypothesisProblem } from './HypothesisProblem';
import { resultCells, resultShort, tradesSummary } from './hypothesisTradesText';
import { rulesText } from './hypothesisEntry';
import { Conditions } from './hypothesisLayers';
import { changedText, damagedRun, directionName, EARLIER, groupsProblem, historyProblem, CHANCE, COUNTED_INTERVAL, LAYERS_COUNT, ruleName, runPeriod, runTitle, savedSummary, formationName, setupTrials, sourceName, timeframesLabel, trialsLine, triedAtAll,
  unknownSetup, yearsShort, yearsText } from './hypothesisPresentation';
import { count, LOCAL_CLOCK, localTime, utc } from './presentation';
import { useRead } from './read';

export const hypothesisHref = (id: string, compare?: string) => '?' + new URLSearchParams({view: 'research', tab: 'hypothesis', hypothesis_run: id, ...(compare ? {hypothesis_compare: compare} : {})});

export const RUNS_HREF = '?' + new URLSearchParams({view: 'research', tab: 'hypothesis', hypothesis_view: 'runs'});
/** Opens in place; with a modifier key it stays an ordinary link. */
export const plainClick = (act: () => void) => (e: MouseEvent) => {
  if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) { e.preventDefault(); act(); }
};
export const NothingSaved = () => <p><strong>Збережених запусків ще немає.</strong><br />Тут з’являться лише завершені запуски.</p>;

const everything: RunsFilter = {setup: null, symbol: null};
/** One list of the page with a place of its own. Another filter starts it from the first page. */
function usePages(setups: Setup[], result: RunsResult, filter: RunsFilter, asked: {version: number; refreshed: number}, active: boolean, sessionLost: (error: unknown) => void) {
  const of = JSON.stringify([filter.setup, filter.symbol, asked.refreshed]);
  const [place, setPlace] = useState<{of: string; cursors: (string | null)[]}>({of, cursors: [null]});
  const cursors = place.of === of ? place.cursors : [null], after = cursors.at(-1) ?? null, page = cursors.length;
  const read = useRead(signal => hypothesisRuns(setups, filter, result, after, signal), active ? [asked.version, of, after ?? 'first'].join() : null, sessionLost);
  const next = read.data?.next_after ?? null, go = (to: (string | null)[]) => setPlace({of, cursors: to});
  return {...read, runs: read.data?.runs, page, next, ready: !active || !!read.data || !!read.error,
    first: () => { if (after === null) read.retry(); else go([null]); }, back: () => go(cursors.slice(0, -1)), forward: () => { if (next) go([...cursors, next]); }};
}
type Pages = ReturnType<typeof usePages>;

/** `version` grows with every saved run; `returnTo` is the run the user has just come back from. The page stays mounted, so its filters and places wait for a return. */
export function HypothesisHistory({setups, visible, version, returnTo, open, toForm, sessionLost}: {
  setups: Setup[]; visible: boolean; version: number; returnTo: string | null; open: (id: string) => void; toForm: () => void; sessionLost: (error: unknown) => void;
}) {
  const [filter, setFilter] = useState(everything), [refreshed, refresh] = useState(0), [unfolded, unfold] = useState({other: false, damaged: false});
  const asked = {version, refreshed}, filtered = filter.setup !== null || filter.symbol !== null;
  const trials = useRead(hypothesisTrials, visible ? [version, refreshed].join() : null, sessionLost);
  const groups = useRead(signal => hypothesisRunsGroups(filter, signal), visible ? [version, refreshed, filter.setup, filter.symbol].join() : null, sessionLost);
  // The choices and the blocks stay in their places while the numbers of another filter are read.
  const [known, setKnown] = useState<RunsGroups | null>(null), counts = groups.data?.counts, told = groups.data ?? known;
  if (groups.data && groups.data !== known) setKnown(groups.data);
  const some = {other: !!told?.counts.other || !!groups.error, damaged: !!told?.counts.damaged};
  const inR = usePages(setups, 'r', filter, asked, visible, sessionLost);
  const others = usePages(setups, 'other', filter, asked, visible && some.other && unfolded.other, sessionLost);
  // Whose a damaged run is nobody knows, so the filters leave this list alone.
  const damaged = usePages(setups, 'damaged', everything, asked, visible && some.damaged && unfolded.damaged, sessionLost);

  const page = useRef<HTMLElement>(null), heading = useRef<HTMLHeadingElement>(null), first = useRef<HTMLSelectElement>(null), focused = useRef<string | null>(null);
  const ready = inR.ready && others.ready && damaged.ready && (!!told || !!groups.error);
  useEffect(() => { focused.current = null; }, [returnTo, visible]);
  useEffect(() => {
    const target = returnTo ?? 'heading';
    if (!visible || focused.current === target) return;
    const row = returnTo === null ? null : page.current?.querySelector<HTMLElement>(`[data-run-id="${returnTo}"] a`);
    if (returnTo !== null && !row && !ready) return;
    focused.current = target;
    (row ?? heading.current)?.focus();
  }, [ready, inR.runs, others.runs, damaged.runs, returnTo, visible]);

  const every = () => { setFilter(everything); first.current?.focus(); };
  const nothing = !groups.data && !groups.error ? <p role="status">Завантажуємо запуски…</p> : filtered ?
    <div className="hypothesis-none"><p>Таких запусків немає.</p><button onClick={every}>Показати всі</button></div> :
    counts && !counts.other && !counts.damaged ? <NothingSaved /> : <p>Запусків із результатом у R ще немає.</p>;
  return <section ref={page} className="hypothesis-runs" aria-label="Усі запуски">
    <div className="page-heading">
      <div className="hypothesis-runs-top"><h2 ref={heading} tabIndex={-1}>Усі запуски</h2>
        <div className="study-actions"><button onClick={() => refresh(n => n + 1)}>Оновити</button><button onClick={toForm}>Нова перевірка</button></div></div>
      {trials.error ? <p className="hypothesis-hint">Кількість перевірок прочитати не вдалося.</p> : trials.data && <Tried setups={setups} value={trials.data} />}
    </div>
    <div className="hypothesis-cases-filter">
      <label>Сетап<select ref={first} value={filter.setup ?? ''} onChange={e => setFilter({...filter, setup: e.target.value || null})}><option value="">Усі</option>
        {told?.setups.map(id => <option key={id} value={id}>{formationName(setups, id)}</option>)}</select></label>
      <label>Валютна пара<select value={filter.symbol ?? ''} onChange={e => setFilter({...filter, symbol: e.target.value || null})}><option value="">Усі</option>
        {told?.symbols.map(symbol => <option key={symbol}>{symbol}</option>)}</select></label>
    </div>
    {groups.error ? <HypothesisProblem problem={groupsProblem(groups.error)} act={groups.retry} /> : null}
    <InR pages={inR} total={counts?.r} nothing={nothing} open={open} />
    {some.other && <Folded title="Запуски без результату в R" total={counts?.other} pages={others} open={open} unfolded={unfolded.other} unfold={other => unfold(now => ({...now, other}))}>
      <p>Тут інша міра: як часто ціна доходила до цілі, без спреду. З таблицею вище не порівнювати. Щоб отримати результат у R, запустіть чинний сетап із ціллю.</p></Folded>}
    {some.damaged && <Folded title="Пошкоджені результати" total={told?.counts.damaged} pages={damaged} open={open} unfolded={unfolded.damaged} unfold={next => unfold(now => ({...now, damaged: next}))}>
      <p>Фільтри на ці запуски не діють: їхній сетап і пара невідомі.</p></Folded>}
    <p className="hypothesis-hint">Спершу нові, до {HISTORY_PAGE} на сторінці. {LOCAL_CLOCK}</p>
  </section>;
}
/** «Запуски з результатом у R · 24»; without the number while it is not known. */
const titled = (title: string, total: number | undefined) => total === undefined ? title : `${title} · ${count(total)}`;

/** What every list has: its wait, its failure and its pages. `top` takes the focus when another page comes. */
function Listed({pages, nothing, top, children}: {pages: Pages; nothing: ReactNode; top: RefObject<HTMLElement | null>; children: (runs: HypothesisRow[]) => ReactNode}) {
  const {runs, error, page, next} = pages, turn = (to: () => void) => () => { to(); top.current?.focus(); };
  return <>
    {error ? <HypothesisProblem problem={historyProblem(error)} act={action => action === 'first-page' ? turn(pages.first)() : pages.retry()} /> :
      !runs ? <p role="status">Завантажуємо запуски…</p> : runs.length ? children(runs) : page === 1 ? nothing : <p>Більше записів немає.</p>}
    {(page > 1 || next) && <div className="native-pages">
      <button disabled={page === 1} onClick={turn(pages.back)}>← Попередні</button><span>Стор. {page}</span>
      <button disabled={!next} onClick={turn(pages.forward)}>Наступні →</button></div>}
  </>;
}
/** Read only after it is unfolded. */
function Folded({title, total, pages, unfolded, unfold, open, children}: {
  title: string; total: number | undefined; pages: Pages; unfolded: boolean; unfold: (open: boolean) => void; open: (id: string) => void; children: ReactNode;
}) {
  const top = useRef<HTMLElement>(null);
  return <details className="research-panel hypothesis-more" open={unfolded} onToggle={e => unfold(e.currentTarget.open)}><summary ref={top}><span>{titled(title, total)}</span></summary>
    <div className="research-history hypothesis-history">{children}{unfolded && <Listed pages={pages} nothing={<p>Записів немає.</p>} top={top}>{runs => <ul>{runs.map(row => <Row key={row.id} row={row} open={open} />)}</ul>}</Listed>}</div></details>;
}
function InR({pages, total, nothing, open}: {pages: Pages; total: number | undefined; nothing: ReactNode; open: (id: string) => void}) {
  const top = useRef<HTMLHeadingElement>(null), id = useId();
  return <section className="research-panel" aria-labelledby={id}><h3 id={id} ref={top} tabIndex={-1}>{titled('Запуски з результатом у R', total)}</h3>
    <p className="hypothesis-hint">R — ризик на угоду: від входу до стопа. Числа після спреду, якщо не написано «до витрат».</p>
    <Listed pages={pages} nothing={nothing} top={top}>{runs => <>{runs.some(({overview}) => overview && resultShort(overview).mark?.tone === 'positive') && <p className="hypothesis-hint">{LUCKY}</p>}
      <table className="hypothesis-table hypothesis-runs-table" aria-labelledby={id}>
      <thead><tr><th scope="col">Сетап і умови</th><th scope="col">Пара, напрям, таймфрейм</th><th scope="col">Роки · запущено</th><th scope="col">Угод</th><th scope="col">На угоду</th>
        <th scope="col">Проти випадкових</th><th scope="col">Заробляє?</th><td aria-hidden="true" /></tr></thead>
      <tbody>{runs.map(row => <RunLine key={row.id} row={row} open={open} />)}</tbody></table></>}</Listed></section>;
}
const LUCKY = `«Заробляє» може бути й випадковим. ${CHANCE}`;
const Two = ({value: [value, range]}: {value: [string, string]}) => <><strong>{value}</strong><small>{range}</small></>;
/** One run of the table; the link of its name covers the whole row. */
function RunLine({row, open}: {row: HypothesisRow; open: (id: string) => void}) {
  const {id, created_us, overview} = row, conditions = useContext(Conditions);
  // Nothing opens without the numbers, so what is known about such a run stands here.
  if (!overview) return <tr data-run-id={id}><td colSpan={8}><strong>{runName(row)}</strong> <span className="hypothesis-damaged">{unreadable(row)}</span> · <time dateTime={utc(created_us)}>{localTime(created_us)}</time><Exact row={row} /></td></tr>;
  const cells = resultCells(overview), {setup, final} = overview, changed = changedText(overview, conditions);
  return <tr data-run-id={id}>
    <th scope="row"><a href={hypothesisHref(id)} aria-label={`Відкрити результат: ${runLabel(row, conditions)}`} onClick={plainClick(() => open(id))}>{ruleName(setup, overview.plan)}</a>{final && <> <span className="research-chip">Фінальна</span></>}
      {!setup.current && <small>{EARLIER}</small>}<small>{[rulesText(overview, conditions), changed && `Змінено: ${changed}`].filter(Boolean).join(' · ') || 'Типові параметри'}</small></th>
    <td>{overview.symbol} · {directionName(overview.direction)}<small>{timeframesLabel(setup, overview.plan, overview)}</small></td>
    <td>{runPeriod(overview)}<small><time dateTime={utc(created_us)}>{localTime(created_us)}</time></small></td>
    <td>{cells.trades}</td>
    {cells.told !== undefined ? <td colSpan={3}>{cells.told}</td> : <><td><Two value={cells.mean} /></td><td>{cells.against ? <Two value={cells.against} /> : '—'}</td>
      <td>{cells.mark ? <span className="hypothesis-mark" data-tone={cells.mark.tone}>{cells.mark.text}</span> : '—'}</td></>}
    <td aria-hidden="true">›</td></tr>;
}

/** Several checks find a difference by chance alone, so their number stands above the results. */
function Tried({setups, value: {setups: each, total}}: {setups: Setup[]; value: Trials}) {
  if (total.checks + total.finals + total.unreadable === 0) return null;
  return <div className="hypothesis-trials"><p>{triedAtAll(total)}</p>
    <details className="hypothesis-details"><summary>За сетапами</summary>
      <p>{trialsLine(total)}</p>
      <p>{COUNTED_INTERVAL}</p>
      <dl>{each.filter(tried => tried.checks + tried.finals > 0 || setups.find(s => s.id === tried.setup)?.current).map(tried => <div key={tried.setup}><dt>{formationName(setups, tried.setup)}</dt><dd>{setupTrials(tried)}</dd></div>)}</dl>
      {total.unreadable > 0 && <p>Пошкоджені результати не враховано: {total.unreadable}</p>}
      <p>{LAYERS_COUNT}</p>
      <p>{CHANCE}</p>
      <p className="hypothesis-hint">Враховано лише запуски, збережені в цьому застосунку.</p></details></div>;
}

const runName = ({overview, unknown}: HypothesisRow) => overview ? ruleName(overview.setup, overview.plan) : unknown ?? damagedRun.name;
const unreadable = ({unknown}: HypothesisRow) => `${unknown ? unknownSetup : damagedRun.text}.`;
/** Everything that tells a run from the others, for the name of its link. */
function runLabel(row: HypothesisRow, conditions: Condition[]): string {
  const run = row.overview!, changed = changedText(run, conditions);
  return [run.final && 'фінальна перевірка', runName(row), !run.setup.current && EARLIER, runTitle(run.symbol, run.setup, run), rulesText(run, conditions), runPeriod(run), changed && `змінено: ${changed}`, localTime(row.created_us)].filter(Boolean).join(', ');
}
const Exact = ({row: {id, created_us, overview}}: {row: HypothesisRow}) => <details className="hypothesis-details"><summary>Точні дані</summary><div>
  <Copy label="Номер запуску" value={id} /><Copy label="Створено, UTC µs" value={created_us} />
  {overview?.years && yearsText(overview.years) !== yearsShort(overview.years) && <p>Роки: {yearsText(overview.years)}</p>}
  {overview && <p className="hypothesis-hint">Решта — у «Технічних деталях» результату.</p>}</div></details>;

/** `compared` is the open run this row is offered to be compared with; without it the row opens its own result. */
export function Row({row, open, compared}: {row: HypothesisRow; open: (id: string) => void; compared?: string}) {
  const {id, created_us, overview} = row, conditions = useContext(Conditions), rules = rulesText(overview ?? {}, conditions), changed = overview && changedText(overview, conditions);
  return <li data-run-id={id}>
    <strong>{runName(row)}</strong>{overview?.final && <> <span className="research-chip">Фінальна</span></>}
    {overview && !overview.setup.current && <p className="hypothesis-hint">{EARLIER}</p>}
    {overview ? <><p>{runTitle(overview.symbol, overview.setup, overview)}</p>{rules && <p>{rules}</p>}<p>{runPeriod(overview)} · {sourceName(overview)}</p></> :
      <p className="hypothesis-damaged">{unreadable(row)}</p>}
    {changed && <p>Змінено: {changed}</p>}
    {overview && <p className="hypothesis-saved-summary">{overview.trades ? tradesSummary(overview.trades) : savedSummary(overview)}</p>}
    <div className="hypothesis-row-actions">
      <time dateTime={utc(created_us)}>{localTime(created_us)}</time>
      <Exact row={row} />
      {overview && <a className="research-action-link" href={compared ? hypothesisHref(compared, id) : hypothesisHref(id)}
        aria-label={`${compared ? 'Порівняти з' : 'Відкрити результат'}: ${runLabel(row, conditions)}`}
        onClick={plainClick(() => open(id))}>{compared ? 'Порівняти →' : 'Відкрити →'}</a>}
    </div></li>;
}
