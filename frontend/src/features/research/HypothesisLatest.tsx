import { useContext, useEffect, useRef } from 'react';
import { hypothesisHistory, type HypothesisRow, type Setup } from '../../api/hypotheses';
import { hypothesisHref, NothingSaved, plainClick, RUNS_HREF } from './HypothesisHistory';
import { HypothesisProblem } from './HypothesisProblem';
import { conditionsShort } from './hypothesisEntry';
import { Conditions } from './hypothesisLayers';
import { damagedRun, directionName, EARLIER, historyProblem, ruleName, runPeriod, unknownSetup } from './hypothesisPresentation';
import { resultShort } from './hypothesisTradesText';
import { historyTime } from './presentation';
import { useRead } from './read';

const SHOWN = 4;
/** Next to the form: the last runs, one glance for each. Everything else about them is on the page of all runs. */
export function HypothesisLatest({setups, visible, version, returnTo, open, toRuns, sessionLost}: {
  setups: Setup[]; visible: boolean; version: number; returnTo: string | null; open: (id: string) => void; toRuns: () => void; sessionLost: (error: unknown) => void;
}) {
  const history = useRead(signal => hypothesisHistory(setups, null, signal), visible ? String(version) : null, sessionLost), runs = history.data?.runs;
  const list = useRef<HTMLUListElement>(null), all = useRef<HTMLAnchorElement>(null), focused = useRef<string | null>(null), read = !!runs || !!history.error;
  useEffect(() => { focused.current = null; }, [returnTo, visible]);
  useEffect(() => {
    if (!visible || !read || !returnTo || focused.current === returnTo) return;
    focused.current = returnTo;
    // A run that is not among the last ones is on the page of all runs.
    (list.current?.querySelector<HTMLElement>(`[data-run-id="${returnTo}"] a`) ?? all.current)?.focus();
  }, [read, returnTo, visible]);
  return <section className="research-panel hypothesis-latest" aria-label="Останні перевірки">
    <h3>Останні перевірки</h3>
    {history.error ? <HypothesisProblem problem={historyProblem(history.error)} act={history.retry} /> : !runs ? <p role="status">Завантажуємо запуски…</p> :
      !runs.length ? <NothingSaved /> : <><ul ref={list}>{runs.slice(0, SHOWN).map(row => <Latest key={row.id} row={row} open={open} />)}</ul>
        <p className="hypothesis-hint">R — ризик на угоду: від входу до стопа. Результат після спреду.</p></>}
    <a ref={all} className="research-action-link" href={RUNS_HREF} onClick={plainClick(toRuns)}>Усі запуски →</a>
  </section>;
}

function Latest({row: {id, created_us, overview, unknown}, open}: {row: HypothesisRow; open: (id: string) => void}) {
  const conditions = useContext(Conditions);
  if (!overview) return <li data-run-id={id}><strong>{unknown ?? damagedRun.name}</strong><p className="hypothesis-damaged">{unknown ? unknownSetup : damagedRun.text}.</p></li>;
  const {text, mark} = resultShort(overview), rules = conditionsShort(overview, conditions);
  return <li data-run-id={id}><a href={hypothesisHref(id)} title={historyTime(created_us) + ' UTC'} onClick={plainClick(() => open(id))}>
    <strong>{ruleName(overview.setup, overview.plan)}</strong>{overview.final && <> <span className="research-chip">Фінальна</span></>}
    {!overview.setup.current && <span className="hypothesis-hint">{EARLIER}</span>}
    <span className="hypothesis-hint">{[overview.symbol, directionName(overview.direction), runPeriod(overview), rules].filter(Boolean).join(' · ')}</span>
    <span className="hypothesis-latest-result"><span>{text}</span>{mark && <span className="hypothesis-mark" data-tone={mark.tone}>{mark.text}</span>}</span></a></li>;
}
