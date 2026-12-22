import { useEffect, useRef, useState } from 'react';
import { hypothesisHistory, type HypothesisRow } from '../../api/hypotheses';
import { Copy } from './Copy';
import { HypothesisProblem } from './HypothesisProblem';
import { changedParameters, historyProblem, reachedOf, runPeriod, runTitle, sourceName } from './hypothesisPresentation';
import { historyTime, utc } from './presentation';
import { useRead } from './read';

export const hypothesisHref = (id: string) => '?' + new URLSearchParams({view: 'research', tab: 'hypothesis', hypothesis_run: id});

/** `version` grows with every saved run; `returnTo` is the run the user has just come back from. */
export function HypothesisHistory({visible, version, returnTo, open, sessionLost}: {
  visible: boolean; version: number; returnTo: string | null; open: (id: string) => void; sessionLost: (error: unknown) => void;
}) {
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const after = cursors.at(-1) ?? null;
  const history = useRead(signal => hypothesisHistory(after, signal), visible ? `${version}:${after ?? 'first'}` : null, sessionLost);
  const first = () => { if (after === null) history.retry(); else setCursors([null]); };
  const list = useRef<HTMLUListElement>(null), focused = useRef<string | null>(null);
  useEffect(() => { focused.current = null; }, [returnTo, visible]);
  useEffect(() => {
    if (!history.data || !returnTo || focused.current === returnTo) return;
    focused.current = returnTo;
    list.current?.querySelector<HTMLElement>(`[data-run-id="${returnTo}"] a`)?.focus();
  }, [history.data, returnTo]);
  const runs = history.data?.runs;
  return <section className="research-panel research-history hypothesis-history" aria-label="Історія гіпотез">
    <div className="section-heading"><h3>Історія гіпотез</h3><button onClick={first}>Оновити</button></div>
    {history.error ? <HypothesisProblem problem={historyProblem(history.error)} act={action => action === 'first-page' ? first() : history.retry()} /> :
      !runs ? <p role="status">Завантажуємо історію…</p> : runs.length === 0 ? after === null ?
        <p><strong>Збережених гіпотез ще немає.</strong><br />Тут з’являться лише завершені запуски.</p> :
        <p>Більше записів немає.</p> :
        <ul ref={list}>{runs.map(row => <Row key={row.id} row={row} open={open} />)}</ul>}
    {(cursors.length > 1 || history.data?.next_after) && <div className="native-pages">
      <button disabled={cursors.length === 1} onClick={() => setCursors(c => c.slice(0, -1))}>← Попередні</button><span>Стор. {cursors.length}</span>
      <button disabled={!history.data?.next_after} onClick={() => { const next = history.data?.next_after; if (next) setCursors(c => [...c, next]); }}>Наступні →</button></div>}
    {!!runs?.length && <p className="hypothesis-hint">Спершу нові · до 25 записів на сторінці · час UTC</p>}
  </section>;
}

function Row({row: {id, created_us, overview}, open}: {row: HypothesisRow; open: (id: string) => void}) {
  const title = overview ? runTitle(overview.symbol, overview) : 'Результат пошкоджено';
  const changed = overview && changedParameters(overview);
  return <li data-run-id={id}>
    <strong>{title}</strong>
    {overview ? <p>{runPeriod(overview)} · {sourceName(overview)} · {reachedOf(overview)}</p> :
      <p className="hypothesis-damaged">Параметри цього запуску прочитати не вдалося.</p>}
    {changed && <p>Змінено: {changed}</p>}
    <div className="hypothesis-row-actions">
      <time dateTime={utc(created_us)}>{historyTime(created_us)}</time>
      <details className="hypothesis-details"><summary>Точні дані</summary><div>
        <Copy label="Номер запуску" value={id} /><Copy label="Створено, UTC µs" value={created_us} />
        {overview && <p className="hypothesis-hint">Решта — у «Технічних деталях» результату.</p>}</div></details>
      {overview && <a className="research-action-link" href={hypothesisHref(id)} aria-label={`Відкрити результат: ${title}, ${runPeriod(overview)}, ${changed ? `змінено: ${changed}, ` : ''}${historyTime(created_us)}`}
        onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) { e.preventDefault(); open(id); } }}>Відкрити →</a>}
    </div></li>;
}
