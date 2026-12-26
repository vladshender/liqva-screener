import { useId, useState } from 'react';
import type { Setup } from '../../api/hypotheses';
import { comparableRuns } from '../../api/hypothesisVariants';
import { Row } from './HypothesisHistory';
import { HypothesisProblem } from './HypothesisProblem';
import { comparableProblem, nothingToCompare, refusalText } from './hypothesisVariantsText';
import { count, LOCAL_CLOCK } from './presentation';
import { useRead } from './read';

const PAGE = 25;
/** The one action of a result with a plan: another saved run to put next to it. */
export function CompareWith({setups, id, compare, sessionLost}: {
  setups: Setup[]; id: string; compare: (id: string) => void; sessionLost: (error: unknown) => void;
}) {
  const [open, setOpen] = useState(false), [shown, setShown] = useState(PAGE), list = useId();
  const found = useRead(signal => comparableRuns(setups, id, signal), open ? id : null, sessionLost), runs = found.data?.runs;
  return <div className="hypothesis-compare">
    <div className="study-actions"><button aria-expanded={open} aria-controls={list} onClick={() => setOpen(!open)}>Порівняти з іншим запуском</button></div>
    <section id={list} className="research-history hypothesis-history" aria-label="Запуски для порівняння" hidden={!open}>
      {found.error ? <HypothesisProblem problem={comparableProblem(found.error)} act={found.retry} /> : !found.data || !runs ? <p role="status">Шукаємо запуски…</p> :
        !runs.length ? <div className="hypothesis-note neutral"><strong>Порівняти поки ні з чим</strong>
          <p>{found.data.reason === null ? nothingToCompare : refusalText(found.data.reason)}</p></div> : <>
          <ul>{runs.slice(0, shown).map(row => <Row key={row.id} row={row} open={compare} compared={id} />)}</ul>
          {runs.length > shown && <button onClick={() => setShown(n => n + PAGE)}>Показати ще · лишилося {count(runs.length - shown)}</button>}
          <p className="hypothesis-hint">Спершу запуски того самого сетапу, нові згори. {LOCAL_CLOCK}</p></>}
    </section></div>;
}
