import { useEffect, useRef } from 'react';
import { hypothesisDetail, hypothesisJob, outcomes, type HypothesisDetail, type HypothesisSummary } from '../../api/hypotheses';
import { TICKS } from '../../api/fxSeries';
import { Copy } from './Copy';
import { HypothesisProblem } from './HypothesisProblem';
import { barsToTarget, coveredPercent, directionLabel, funnel, headline, noZones, outcomeLabels, resultLimits, resultProblem, runPeriod, share,
  windowText, zoneLabel, zonesGenitive } from './hypothesisPresentation';
import { count, historyTime, plural, utc } from './presentation';
import { useRead } from './read';

export function HypothesisResult({id, visible, back, sessionLost}: {
  id: string; visible: boolean; back: () => void; sessionLost: (error: unknown) => void;
}) {
  const result = useRead(signal => hypothesisDetail(id, signal), id, sessionLost);
  // The result carries no save time; the run with the same id does. Without an answer the line is left out.
  const saved = useRead(signal => hypothesisJob(id, signal), result.data ? id : null, sessionLost).data;
  const title = useRef<HTMLHeadingElement>(null);
  const ready = !!result.data, failed = !!result.error;
  useEffect(() => { if (visible && (ready || failed)) title.current?.focus(); }, [visible, ready, failed]);
  const savedAt = saved?.state === 'succeeded' ? <span className="hypothesis-saved">Збережено <time dateTime={utc(saved.updated_us)}>{historyTime(saved.updated_us)}</time> UTC</span> : null;
  return <section className="research-result hypothesis-result" aria-label="Результат гіпотези" data-run-id={ready ? id : undefined}>
    <div className="research-result-top"><span>Дослідження <span aria-hidden="true">/</span> <strong>Гіпотеза</strong></span>{savedAt}
      <button onClick={back}>← До історії</button></div>
    {result.data ? <Details value={result.data} id={id} title={title} savedAt={savedAt} back={back} /> :
      result.error ? <section className="research-panel"><h2 ref={title} tabIndex={-1}>Результат гіпотези</h2>
        <HypothesisProblem problem={resultProblem(result.error)} act={action => action === 'history' ? back() : result.retry()} /></section> :
        <p role="status">Завантажуємо результат…</p>}
  </section>;
}

function Details({value, id, title, savedAt, back}: {
  value: HypothesisDetail; id: string; title: React.RefObject<HTMLHeadingElement | null>; savedAt: React.ReactNode; back: () => void;
}) {
  const {request, spec, summary, source} = value, {candidates, terminal} = summary;
  return <>
    <header className="research-hero">
      <div className="research-context"><strong>{source.profile.symbol}</strong><span className="research-chip">FX</span>
        <span className="research-chip">{directionLabel(request.direction)}</span><span className="research-chip">Зона {zoneLabel(request.zone_tf_s)}</span>
        <span>{request.series_family === TICKS ? 'Тіки' : 'Хвилинні бари MT5'} · {runPeriod(request)} (UTC)</span></div>
      <h2 ref={title} tabIndex={-1}>FVG → повернення → відбиття → Swing</h2>
      {candidates ? <p className="hypothesis-headline">{headline(summary)}</p> : <div className="hypothesis-problem">
        <div className="hypothesis-note neutral"><strong>{noZones}</strong><p>За цей період не утворилося жодної зони FVG.</p></div>
        <div className="study-actions"><button onClick={back}>До історії</button></div></div>}
      {savedAt}
    </header>
    <div className="hypothesis-result-grid">
      {candidates > 0 && <><Funnel summary={summary} /><Bars summary={summary} /></>}
      <section className="research-panel hypothesis-outcomes" aria-labelledby="hypothesis-outcomes"><h3 id="hypothesis-outcomes">Чим завершилися зони</h3>
        <table className="hypothesis-table"><thead><tr><th scope="col">Стан</th><th scope="col">Що сталося</th><th scope="col">Зон</th><th scope="col">Частка</th></tr></thead>
          <tbody>{outcomes.map(key => <tr key={key}><th scope="row">{outcomeLabels[key].name}</th><td>{outcomeLabels[key].note}</td>
            <td>{count(terminal[key])}</td><td>{share(terminal[key], candidates)}</td></tr>)}</tbody>
          <tfoot><tr><th scope="row" colSpan={2}>Усього</th><td>{count(candidates)}</td><td>{share(candidates, candidates)}</td></tr></tfoot></table></section>
      <section className="research-panel hypothesis-limits" aria-labelledby="hypothesis-limits"><h3 id="hypothesis-limits">Чого результат не показує</h3>
        <ul>{resultLimits.map(text => <li key={text}>{text}</li>)}</ul></section>
      <section className="research-panel hypothesis-spec" aria-labelledby="hypothesis-spec"><h3 id="hypothesis-spec">Параметри запуску</h3>
        <dl><dt>Чекати повернення</dt><dd>{windowText(spec.return_bars)}</dd><dt>Чекати відбиття</dt><dd>{windowText(spec.rejection_bars)}</dd>
          <dt>Чекати цілі</dt><dd>{windowText(spec.target_bars)}</dd><dt>Swing до / після</dt><dd>{spec.swing_left} / {spec.swing_right}</dd>
          <dt>Тінь</dt><dd>від {spec.wick_numerator}/{spec.wick_denominator} свічки</dd></dl>
        <details className="hypothesis-details"><summary>Технічні деталі</summary>
          <Copy label="Номер запуску" value={id} />
          {(['series_id', 'revision_id', 'manifest_sha256'] as const).map(key => <Copy key={key} label={key} value={source.dataset[key]} />)}
          {(['spec_id', 'source_id', 'events_sha256'] as const).map(key => <Copy key={key} label={key} value={value[key]} />)}
          <p>Подій у журналі: {count(value.event_count)}</p>
          {source.grids.map(grid => <p key={grid.timeframe_s}>Свічки {zoneLabel(grid.timeframe_s)}: повних {count(grid.usable_bars)} з {count(grid.session_bars)} ({coveredPercent(grid)})</p>)}
          <p>Сервер {source.profile.server}</p></details></section>
    </div>
    <p className="hypothesis-hint">Описовий результат на історичних даних. Не прогноз і не порада.</p>
  </>;
}

function Funnel({summary}: {summary: HypothesisSummary}) {
  const {candidates} = summary;
  return <section className="research-panel hypothesis-funnel" aria-labelledby="hypothesis-funnel"><h3 id="hypothesis-funnel">Скільки зон дійшло до кожного кроку</h3>
    <p className="muted">Усі частки — від {count(candidates)} {plural(candidates, 'сформованої зони', 'сформованих зон', 'сформованих зон')}.</p>
    <table className="hypothesis-table"><thead><tr><th scope="col">Крок</th><td aria-hidden="true" /><th scope="col">Зон</th><th scope="col">Частка</th><th scope="col">Далі не пішли</th></tr></thead>
      <tbody>{funnel(summary).map(({step, label, zones, share: part, lost}) => <tr key={step}><th scope="row">{label}</th>
        <td aria-hidden="true"><span className="hypothesis-bar">{zones > 0 && <i style={{width: `${100 * zones / candidates}%`}} />}</span></td>
        <td>{count(zones)}</td><td>{part}</td><td>{lost === null ? '—' : count(lost)}</td></tr>)}</tbody></table></section>;
}

function Bars({summary: {bars_to_target: {observations, p25, median, p75}}}: {summary: HypothesisSummary}) {
  return <section className="research-panel hypothesis-time" aria-labelledby="hypothesis-time"><h3 id="hypothesis-time">Час до цілі</h3>
    {p25 === null || median === null || p75 === null ? <p>Немає що рахувати: жодна зона не досягла цілі.</p> : <>
      <p className="muted">Рахуємо лише для {zonesGenitive(observations)}, {plural(observations, 'яка досягла', 'які досягли', 'які досягли')} цілі.</p>
      <dl><dt>25% зон — не довше ніж</dt><dd>{barsToTarget(p25)}</dd><dt>50% зон (медіана)</dt><dd>{barsToTarget(median)}</dd>
        <dt>75% зон — не довше ніж</dt><dd>{barsToTarget(p75)}</dd></dl>
      <p className="hypothesis-hint">Бар — свічка 5 хв. Відлік починається з першої повної свічки після вибору цілі.</p></>}
  </section>;
}
