import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError } from '../../api/client';
import { autoSource, candidates, covers, seriesBounds, streamedFxSeries, TICKS, type FxPeriod } from '../../api/fxSeries';
import { hypothesisPreflight, type HypothesisPreflight } from '../../api/hypotheses';
import { utcInput } from '../../api/studyJobs';
import { allSeriesBounds, fxDate, fxInput, fxLimitations, fxSourceLabel } from './fxPresentation';
import { defaultHypothesisPeriod, emptyFields, fieldsFrom, hypothesisPeriodProblems, hypothesisRequest, parameterProblem, parameterValue,
  quoted, ticksWithGaps, typicalParameters, type FormField, type HypothesisFields, type ParameterField } from './hypothesisForm';
import type { HypothesisLaunch } from './hypothesisLaunch';
import { barsDuration, checkProblem, conflictingLaunch, coveredPercent, damagedRequest, directionLabel, gappedTicks, refusalProblem, rejectedLaunch,
  unknownLaunch, weakestGrid, zoneLabel, type HypothesisAction } from './hypothesisPresentation';
import { HypothesisProblem } from './HypothesisProblem';
import { HypothesisProgress } from './HypothesisProgress';
import { requestFailure } from './LoadFailure';
import { PeriodAlert } from './PeriodAlert';
import { plural, readableUtc } from './presentation';
import { useRead } from './read';

const sequence = [
  ['Зона FVG', 'Три свічки утворили зону'], ['Повернення', 'Ціна торкнулася ближньої межі зони'],
  ['Відбиття', 'Свічка торкнулася зони й закрилася поза нею, є тінь'], ['Ціль', 'Найближчий свіжий Swing на шляху ціни'],
];
const parameterLabels: [ParameterField, string][] = [
  ['returnBars', 'Чекати повернення, свічок 5 хв'], ['rejectionBars', 'Чекати відбиття, свічок 5 хв'], ['targetBars', 'Чекати цілі, свічок 5 хв'],
  ['swingLeft', 'Swing: свічок до'], ['swingRight', 'Swing: свічок після'], ['wick', 'Тінь: частка свічки, від'],
];
const waits: ParameterField[] = ['returnBars', 'rejectionBars', 'targetBars'];

// The server reads the period to the end whatever the browser does, so a second check would only wait behind
// the first one. The marker outlives the component: coming back to the page must not start another check.
let running: Promise<unknown> | null = null;

type Checked = {answer: HypothesisPreflight} | {error: unknown};

export function HypothesisSetup({launch, history, refreshHistory, open, sessionLost}: {
  launch: HypothesisLaunch; history: ReactNode; refreshHistory: () => void; open: (id: string) => void; sessionLost: (error: unknown) => void;
}) {
  const [catalogVersion, reloadCatalog] = useState(0);
  const catalog = useRead(streamedFxSeries, String(catalogVersion), sessionLost);
  const [fields, setFields] = useState<HypothesisFields>(emptyFields);
  const [chosenSymbol, setSymbol] = useState(''), [mode, setMode] = useState('auto');
  const [missingSource, setMissingSource] = useState(false);
  const [checked, setChecked] = useState<Checked | null>(null), [checking, setChecking] = useState(running !== null);
  const [focus, setFocus] = useState<{target: 'period' | 'form'} | null>(null);
  const generation = useRef(0), alive = useRef(true), stale = useRef(running !== null);
  const heading = useRef<HTMLHeadingElement>(null), advanced = useRef<HTMLDetailsElement>(null);
  const inputs = useRef<Partial<Record<FormField, HTMLInputElement | null>>>({});

  useEffect(() => {
    alive.current = true;
    void running?.finally(() => { if (alive.current) setChecking(false); });
    return () => { alive.current = false; };
  }, []);
  useEffect(() => { if (focus) (focus.target === 'period' ? inputs.current.start : heading.current)?.focus(); }, [focus]);

  const series = catalog.data;
  const symbols = [...new Set(series?.map(s => s.profile.symbol))].sort();
  const symbol = symbols.includes(chosenSymbol) ? chosenSymbol : symbols[0] ?? '';
  const options = candidates(series ?? [], symbol);
  const manual = options.find(s => s.series_id === mode);
  const bounds = manual ? seriesBounds(manual) : allSeriesBounds(options);
  let period: FxPeriod | null = null;
  try { period = {start: BigInt(utcInput(fields.start)), end: BigInt(utcInput(fields.end))}; }
  catch { /* the date inputs may be incomplete */ }
  const auto = period ? autoSource(options, symbol, period) : null;
  const source = period && manual ? (covers(manual, period) ? manual : null) : auto?.source ?? null;
  const issues = period && bounds ? hypothesisPeriodProblems(period, fields.zone, bounds, symbol) : [];
  const uncovered = !!(period && bounds && !issues.length && !source);
  const gapped = uncovered && !manual ? ticksWithGaps(options, period!) : null, gap = uncovered && !gapped;
  const body = period && source && !issues.length ? hypothesisRequest(fields, source, period) : null;
  const m1 = source?.series_family === TICKS ? auto?.m1 ?? null : null;

  const invalidate = () => { generation.current++; stale.current = true; setChecked(null); };
  const change = (next: Partial<HypothesisFields>) => { invalidate(); setFields(f => ({...f, ...next})); };
  const showPeriod = (next: FxPeriod | null) => change({start: next ? fxInput(next.start) : '', end: next ? fxInput(next.end) : ''});
  const chooseSymbol = (next: string) => {
    setSymbol(next); setMode('auto'); setMissingSource(false);
    showPeriod(defaultHypothesisPeriod(candidates(series ?? [], next)));
  };
  const chooseSource = (id: string) => { invalidate(); setMissingSource(false); setMode(id); };

  // A request restored from this tab is shown exactly as it was sent.
  const request = launch.intent;
  useEffect(() => {
    if (!request || body && JSON.stringify(body) === JSON.stringify(request.body)) return;
    invalidate(); setFields(fieldsFrom(request.body)); setSymbol(request.symbol); setMode(request.body.series_id);
  }, [request?.key]);
  useEffect(() => {
    if (!series) return;
    invalidate();
    const lost = mode !== 'auto' && !manual;
    if (lost) { setMode('auto'); setMissingSource(true); }
    else if (request && mode === auto?.source?.series_id) setMode('auto');
    if (!fields.start && !fields.end || chosenSymbol !== '' && chosenSymbol !== symbol) {
      showPeriod(defaultHypothesisPeriod(manual ? [manual] : options));
    }
    setSymbol(symbol);
  }, [series]);

  const check = async () => {
    if (!body || running || launch.locked) return;
    const attempt = ++generation.current;
    stale.current = false;
    setChecked(null); setChecking(true);
    const answer = hypothesisPreflight(body);
    running = answer;
    let next: Checked;
    try {
      const value = await answer;
      if (value.available && (value.source.profile.symbol !== symbol || value.source.profile.server !== source!.profile.server)) throw Error('invalid_response');
      next = {answer: value};
    } catch (error) { next = {error}; }
    if (running === answer) running = null;
    if (!alive.current) return;
    setChecking(false);
    if ('error' in next && next.error instanceof ApiError && next.error.status === 401) sessionLost(next.error);
    else if (attempt === generation.current) setChecked(next);
  };
  const act = (action: HypothesisAction) => {
    if (action === 'repeat') return launch.repeat();
    if (action === 'refresh-history') return refreshHistory();
    if (action === 'ticks' && gapped) return chooseSource(gapped.series_id);
    if (action === 'recheck' || action === 'reload') return void check();
    if (launch.locked && !launch.leave()) return;
    if (action === 'm1' && m1) return chooseSource(m1.series_id);
    invalidate();
    if (action === 'catalog') return reloadCatalog(n => n + 1);
    setFocus({target: action === 'period' ? 'period' : 'form'});
  };

  const attempt = launch.attempt, preparing = attempt?.state === 'preparing';
  const inProgress = launch.id !== null;
  const passed = checked && 'answer' in checked && checked.answer.available ? checked.answer.source : null;
  const problem = launch.damaged ? damagedRequest : !attempt || preparing ? null :
    attempt.state === 'conflict' ? conflictingLaunch : attempt.state === 'unknown' ? unknownLaunch(attempt.error) : rejectedLaunch(attempt.error, !!m1);
  const checkIssue = !checked ? null : 'error' in checked ? checkProblem(checked.error, !!m1) :
    checked.answer.available ? null : refusalProblem(checked.answer.reason, checked.answer.message, !!m1);
  const issueOf = (field: 'start' | 'end') => issues.find(issue => issue.field === field);
  const problemId = (field: 'start' | 'end') => issueOf(field) || !fields[field] ? `hypothesis-${field}-problem` : gap ? 'hypothesis-gap-problem' : null;
  const wrongParameters = parameterLabels.map(([field]) => field).filter(field => parameterProblem(field, parameterValue(fields, field)));
  const wrongFields: FormField[] = [...(['start', 'end'] as const).filter(field => bounds && problemId(field) !== null), ...wrongParameters];
  const goToProblem = () => {
    const [first] = wrongFields;
    if (first !== 'start' && first !== 'end' && advanced.current) advanced.current.open = true;
    inputs.current[first]?.focus();
  };
  const returnBars = parameterValue(fields, 'returnBars');
  const candles = (value: string) => plural(Number(value) || 0, 'свічки', 'свічок', 'свічок');

  return <div className="study-layout hypothesis-layout">
    {inProgress && <HypothesisProgress launch={launch} m1={!!m1} act={act} open={open} />}
    <section className="research-panel study-form hypothesis-form" aria-label="Нова гіпотеза" hidden={inProgress}>
      <fieldset disabled={launch.locked}><legend className="sr-only">Послідовність, дані й параметри гіпотези</legend>
        <h3 ref={heading} tabIndex={-1}>1. Послідовність</h3>
        <p>Чи доходить ціна до Swing після повернення до зони FVG і відбиття від неї.</p>
        <ol className="hypothesis-sequence">{sequence.map(([name, text], i) => <li key={name}><strong><span aria-hidden="true">{i + 1}</span> {name}</strong>
          <span>{text}</span></li>)}</ol>
        <p className="hypothesis-hint">Якщо свічка закрилася за дальньою межею зони, це злам: зону далі не розглядаємо.</p>

        <h3>2. Дані</h3>
        {catalog.error ? <PeriodAlert title="Не вдалося завантажити список даних" actions={<button onClick={catalog.retry}>Повторити запит</button>}>
          <p>{requestFailure(catalog.error, 'fx-catalog').message}</p></PeriodAlert> : !series && <p role="status">Завантажуємо список даних…</p>}
        {series?.length === 0 && <div className="hypothesis-problem"><div className="hypothesis-note neutral" role="status"><strong>FX-даних ще немає</strong>
          <p>Імпорт у розділі «Дані» поки недоступний, його виконують окремим скриптом.</p></div>
          <div className="study-actions"><button onClick={() => reloadCatalog(n => n + 1)}>Оновити список даних</button></div></div>}
        {!!symbols.length && <>
          <div className="study-fields">
            <label>Інструмент <select aria-label="Інструмент" value={symbol} onChange={e => chooseSymbol(e.target.value)}>
              {symbols.map(item => <option key={item}>{item}</option>)}</select></label>
            <div className="hypothesis-field"><span>Дані</span><p className="hypothesis-source">
              {source ?? manual ? <strong>{fxSourceLabel((source ?? manual)!.series_family)}</strong> : <strong>—</strong>}
              {!manual && source && <span className="muted">вибрано автоматично</span>}</p></div>
          </div>
          <p className="hypothesis-hint">{fxLimitations}</p>
          {missingSource && <p role="status">Вибрані дані більше недоступні</p>}
          <details className="hypothesis-details"><summary>Технічні деталі джерела</summary>
            <label className="study-check"><input type="radio" name="hypothesis-source" checked={!manual} onChange={() => chooseSource('auto')} /> Автоматично</label>
            {options.map(item => <label className="study-check" key={item.series_id}>
              <input type="radio" name="hypothesis-source" checked={manual === item} onChange={() => chooseSource(item.series_id)} />
              <span>{fxSourceLabel(item.series_family)} · {item.profile.server} · {readableUtc(item.coverage.start_us)} — {readableUtc(item.coverage.end_us)} UTC
                <small className="study-frozen">Серія {item.series_id.slice(0, 11)}… · ревізія {item.revision_id.slice(0, 8)}… · маніфест {item.manifest_sha256.slice(0, 8)}…</small></span>
            </label>)}
            <button onClick={() => { invalidate(); reloadCatalog(n => n + 1); }}>Оновити список даних</button></details>
        </>}

        <h3>3. Період і параметри</h3>
        <div className="study-fields">
          {(['start', 'end'] as const).map(field => <div key={field}>
            <label>{field === 'start' ? 'Від (UTC)' : 'До (UTC, не включно)'}
              <input ref={node => { inputs.current[field] = node; }} type="datetime-local" value={fields[field]} disabled={!bounds}
                min={bounds ? fxInput(bounds.start) : undefined} max={bounds ? fxInput(bounds.end) : undefined}
                aria-invalid={!!bounds && problemId(field) !== null} aria-describedby={problemId(field) ?? 'hypothesis-period-hint'}
                onChange={e => change({[field]: e.target.value})} /></label>
            {issueOf(field) && issueOf(field)!.title === null && <p id={`hypothesis-${field}-problem`} className="study-field-error">{issueOf(field)!.text}</p>}
            {bounds && !fields[field] && <p id={`hypothesis-${field}-problem`} className="study-field-error">Вкажіть дату й час.</p>}
          </div>)}
          {issues.filter(issue => issue.title !== null).map(({field, title, text, fix}) => <div key={field} className="study-period-note" id={`hypothesis-${field}-problem`}>
            <PeriodAlert title={title!} actions={fix && <button onClick={() => change({
              ...(fix.start === undefined ? {} : {start: fxInput(fix.start)}), ...(fix.end === undefined ? {} : {end: fxInput(fix.end)})})}>{fix.label}</button>}>
              <p>{text}</p></PeriodAlert></div>)}
          {gap && <div className="study-period-note" id="hypothesis-gap-problem"><PeriodAlert title="Період поза даними">
            <p>Виберіть період, який покриває одне з доступних джерел.</p></PeriodAlert></div>}
          {gapped && <div className="study-period-note"><HypothesisProblem problem={gappedTicks} act={act} /></div>}
          {bounds && <p id="hypothesis-period-hint" className="hypothesis-hint study-period-note">
            Дані {symbol} є з {fxDate(bounds.start)} до {fxDate(bounds.end - 1n)} (UTC). Період — не довший за один рік.</p>}
          <Choice label="Напрям" value={fields.direction} values={['long', 'short']} name={directionLabel} choose={direction => change({direction})} />
          <div><Choice label="Таймфрейм зони" value={fields.zone} values={[300, 3600]} name={zoneLabel} choose={zone => change({zone})} />
            <p className="hypothesis-hint">Кроки після зони завжди перевіряємо на свічках 5 хв.</p></div>
        </div>
        <details ref={advanced} className="study-advanced hypothesis-parameters"><summary><strong>Додаткові параметри</strong>
          {wrongParameters.length > 0 ? <span className="study-field-error">Виправте {wrongParameters.length > 1 ? 'поля' : 'поле'} {quoted(wrongParameters)}</span> :
            <span>Повернення до {returnBars} {candles(returnBars)} · відбиття до {fields.rejectionBars} · ціль до {fields.targetBars} · Swing {fields.swingLeft} / {fields.swingRight} · тінь від {fields.wick} свічки</span>}</summary>
          <div className="hypothesis-parameter-grid">{parameterLabels.map(([field, label]) => {
            const value = parameterValue(fields, field), wrong = parameterProblem(field, value), note = wrong ?? (waits.includes(field) ? `= ${barsDuration(Number(value))}` : null);
            return <div key={field}><label>{label}<input ref={node => { inputs.current[field] = node; }} inputMode={field === 'wick' ? 'text' : 'numeric'} value={value} aria-invalid={!!wrong}
              aria-describedby={note ? `hypothesis-${field}-note` : undefined} onChange={e => change({[field]: e.target.value})} /></label>
              {note && <p id={`hypothesis-${field}-note`} className={wrong ? 'study-field-error' : 'hypothesis-hint'}>{note}</p>}</div>;
          })}</div>
          <div className="hypothesis-parameter-foot"><p className="hypothesis-hint">Для зони 1 год типове повернення — 288 свічок (24 год). Swing, старший за 24 год, ціллю не буває.</p>
            <button className="research-text-button" onClick={() => change(typicalParameters)}>Типові значення</button></div>
        </details>
      </fieldset>
    </section>
    <div className="study-side">
      <section className="research-panel study-preflight" aria-label="Перевірка перед запуском" hidden={inProgress}>
        <h3>4. Перевірка перед запуском</h3>
        {preparing ? <div role="status"><strong>Готуємо запуск</strong>
          <p>Сервер ще раз читає дані. Це кілька секунд. Повторне натискання не створить другий запуск.</p></div> :
          problem ? <HypothesisProblem problem={problem} act={act} /> : <>
            {wrongFields.length > 0 && <div className="hypothesis-note error"><p role="status">Спершу виправте: {quoted(wrongFields)}</p>
              <button onClick={goToProblem}>Перейти до поля</button></div>}
            {checking && <div role="status"><strong>Перевіряємо дані…</strong>
              <p>{stale.current ? 'Форму змінено. Чекаємо, поки сервер завершить попередню перевірку.' : 'Читаємо вибраний період. Для року це кілька секунд.'}</p></div>}
            {checkIssue && <HypothesisProblem problem={checkIssue} act={act} disabled={checking} />}
            {passed && <>
              <div role="status" className="study-checked"><strong>Перевірку пройдено</strong>
                <p>Повних даних {coveredPercent(weakestGrid(passed.grids))} · потрібно щонайменше 90%</p></div>
              {passed.grids.some(grid => grid.usable_bars < grid.session_bars) &&
                <p>Де даних бракує, зона отримає стан «Невідомо». Вихідні й закриття ринку в повноті не рахуються.</p>}
              <details className="hypothesis-details"><summary>Технічні деталі перевірки</summary>{passed.grids.map(grid =>
                <p key={grid.timeframe_s}>Свічки {zoneLabel(grid.timeframe_s)}: повних {grid.usable_bars} з {grid.session_bars} ({coveredPercent(grid)})</p>)}</details>
            </>}
          </>}
        {launch.storageError && <p role="alert" className="error">{launch.storageError}</p>}
        {preparing ? <div className="study-actions"><button disabled>Готуємо запуск…</button></div> : !problem && <div className="study-actions hypothesis-start">
          {/* «Повторити перевірку» in the refusal is the same action. */}
          {!checkIssue?.actions.includes('recheck') &&
            <button disabled={!body || checking || launch.locked} onClick={check}>{checking ? 'Перевіряємо…' : 'Перевірити дані'}</button>}
          <button className="primary" disabled={!body || !passed || launch.locked} onClick={() => { if (body && passed) launch.start(body, symbol); }}>Запустити гіпотезу</button>
        </div>}
        <p className="hypothesis-hint">Рік даних рахується приблизно пів хвилини. Результат описовий: прибуток не обчислюється.</p>
      </section>
      {history}
    </div>
  </div>;
}

function Choice<T extends string | number>({label, value, values, name, choose}: {
  label: string; value: T; values: readonly T[]; name: (value: T) => string; choose: (value: T) => void;
}) {
  return <div className="hypothesis-field"><span aria-hidden="true">{label}</span><div className="observation-filters" role="group" aria-label={label}>
    {values.map(item => <button type="button" key={item} aria-pressed={value === item} onClick={() => { if (item !== value) choose(item); }}>{name(item)}</button>)}
  </div></div>;
}
