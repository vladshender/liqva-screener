import { useEffect, useRef, useState, type ReactNode } from 'react';
import { autoSource, candidates, covers, seriesBounds, streamedFxSeries, TICKS, type FxPeriod } from '../../api/fxSeries';
import { ApiError } from '../../api/client';
import { RESERVED_START, type Setup } from '../../api/hypotheses';
import { utcInput } from '../../api/studyJobs';
import { allSeriesBounds, fxDate, fxInput, fxLimitations, fxSourceLabel } from './fxPresentation';
import { changedParameters, defaultHypothesisPeriod, emptyFields, fieldsFrom, hypothesisPeriodProblems, hypothesisRequest, isWindow, parameterFields,
  parameterNumbers, parameterProblem, parameterValue, quoted, reservedYear, ticksWithGaps, type HypothesisFields } from './hypothesisForm';
import type { HypothesisLaunch } from './hypothesisLaunch';
import { barsDuration, conflictingLaunch, damagedRequest, directionLabel, gappedTicks, rejectedFinal, rejectedLaunch, unknownLaunch, unknownSetup, zoneLabel,
  type HypothesisAction } from './hypothesisPresentation';
import { FinalLaunch } from './HypothesisFinal';
import { HypothesisProblem } from './HypothesisProblem';
import { HypothesisProgress } from './HypothesisProgress';
import { requestFailure } from './LoadFailure';
import { PeriodAlert } from './PeriodAlert';
import { readableUtc } from './presentation';
import { useRead } from './read';

export function HypothesisSetup({setups, launch, history, refreshHistory, open, sessionLost}: {
  setups: Setup[]; launch: HypothesisLaunch; history: ReactNode; refreshHistory: () => void; open: (id: string) => void; sessionLost: (error: unknown) => void;
}) {
  const [catalogVersion, reloadCatalog] = useState(0);
  const catalog = useRead(streamedFxSeries, String(catalogVersion), sessionLost);
  const [fields, setFields] = useState<HypothesisFields>(emptyFields);
  const [chosenSymbol, setSymbol] = useState(''), [mode, setMode] = useState('auto');
  const [missingSource, setMissingSource] = useState(false);
  const [focus, setFocus] = useState<{target: 'period' | 'form'} | null>(null);
  const heading = useRef<HTMLHeadingElement>(null), advanced = useRef<HTMLDetailsElement>(null);
  const inputs = useRef<Record<string, HTMLInputElement | null>>({});
  useEffect(() => { if (focus) (focus.target === 'period' ? inputs.current.start : heading.current)?.focus(); }, [focus]);

  const setup = setups.find(s => s.id === fields.setup), parameters = setup ? parameterFields(setup) : [];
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
  const body = setup && period && source && !issues.length ? hypothesisRequest(fields, setup, source, period) : null;
  const m1 = source?.series_family === TICKS ? auto?.m1 ?? null : null;

  // Only the server's own refusal opens the form again, and the first change lets the refused request go.
  const attempt = launch.attempt, frozen = launch.locked && attempt?.state !== 'rejected';
  const edit = (apply: () => void) => { if (!launch.locked || launch.leave()) apply(); };
  const setPeriod = (next: FxPeriod | null) =>
    setFields(f => ({...f, start: next ? fxInput(next.start) : '', end: next ? fxInput(next.end) : ''}));
  const change = (next: Partial<HypothesisFields>) => edit(() => setFields(f => ({...f, ...next})));
  const chooseSymbol = (next: string) => edit(() => {
    setSymbol(next); setMode('auto'); setMissingSource(false);
    setPeriod(defaultHypothesisPeriod(candidates(series ?? [], next)));
  });
  const chooseSource = (id: string) => edit(() => { setMissingSource(false); setMode(id); });
  const reload = () => edit(() => reloadCatalog(n => n + 1));

  // A request restored from this tab is shown exactly as it was sent; a final check never enters the form.
  const final = launch.intent?.body.final_of ? launch.intent : null, request = final ? null : launch.intent;
  useEffect(() => {
    if (!request || body && JSON.stringify(body) === JSON.stringify(request.body)) return;
    setFields(fieldsFrom(request.body, setups)); setSymbol(request.symbol); setMode(request.body.series_id);
  }, [request?.key]);
  // These corrections follow the data, not the user, so they never touch a stored request.
  useEffect(() => {
    if (!series) return;
    const lost = mode !== 'auto' && !manual;
    if (lost) { setMode('auto'); setMissingSource(true); }
    else if (request && mode === auto?.source?.series_id) setMode('auto');
    if (!fields.start && !fields.end || chosenSymbol !== '' && chosenSymbol !== symbol) {
      setPeriod(defaultHypothesisPeriod(manual ? [manual] : options));
    }
    setSymbol(symbol);
  }, [series]);

  const act = (action: HypothesisAction) => {
    if (action === 'repeat') return launch.repeat();
    if (action === 'origin' || action === 'existing') {
      const run = action === 'origin' ? final?.body.final_of : attempt?.error instanceof ApiError ? attempt.error.runId : null;
      if (run && launch.leave()) open(run);
      return;
    }
    if (action === 'refresh-history') return refreshHistory();
    if (action === 'ticks' && gapped) return chooseSource(gapped.series_id);
    if (action === 'm1' && m1) return chooseSource(m1.series_id);
    if (action === 'catalog') return reload();
    edit(() => setFocus({target: action === 'period' ? 'period' : 'form'}));
  };

  const preparing = attempt?.state === 'preparing', inProgress = launch.id !== null;
  const problem = launch.damaged ? damagedRequest : !attempt || preparing ? null :
    attempt.state === 'conflict' ? conflictingLaunch : attempt.state === 'unknown' ? unknownLaunch(attempt.error) :
      final ? rejectedFinal(attempt.error) : rejectedLaunch(attempt.error, !!m1);
  const issueOf = (field: 'start' | 'end') => issues.find(issue => issue.field === field);
  const problemId = (field: 'start' | 'end') => issueOf(field) || !fields[field] ? `hypothesis-${field}-problem` : gap ? 'hypothesis-gap-problem' : null;
  const wrongParameters = parameters.filter(field => parameterProblem(field, parameterValue(fields, field)));
  const wrongFields = [...([['start', 'Від'], ['end', 'До']] as const).filter(([key]) => bounds && problemId(key) !== null).map(([key, label]) => ({key, label})),
    ...wrongParameters];
  const goToProblem = () => {
    const [{key}] = wrongFields;
    if (key !== 'start' && key !== 'end' && advanced.current) advanced.current.open = true;
    inputs.current[key]?.focus();
  };
  const numbers = setup && parameterNumbers(fields, setup);

  return <div className="study-layout hypothesis-layout">
    {inProgress && <HypothesisProgress setups={setups} launch={launch} m1={!!m1} act={act} open={open} />}
    {final && !inProgress && <FinalLaunch setups={setups} intent={final} problem={problem} act={act} storageError={launch.storageError} />}
    <section className="research-panel study-form hypothesis-form" aria-label="Нова гіпотеза" hidden={inProgress || !!final}>
      <h3 ref={heading} tabIndex={-1}>Нова гіпотеза</h3>
      <fieldset disabled={frozen}><legend className="sr-only">Сетап, дані й період</legend>
        <label>Сетап <select value={fields.setup} aria-describedby="hypothesis-setup-note" onChange={e => change({setup: e.target.value, parameters: {}})}>
          {!setup && <option value={fields.setup}>{fields.setup}</option>}
          {setups.map(({id, name}) => <option key={id} value={id}>{name}</option>)}</select></label>
        <p id="hypothesis-setup-note" className={setup ? undefined : 'study-field-error'}>{setup ? setup.description : unknownSetup + '.'}</p>
        {setup && <details className="study-advanced hypothesis-section"><summary><strong>Як працює сетап</strong></summary>
          <ol className="hypothesis-sequence">{setup.steps.map(({state, name, note}) => <li key={state}><strong>{name}</strong><span>{note}</span></li>)}</ol>
          <p className="hypothesis-hint">Перший крок шукаємо на вибраному таймфреймі, решту перевіряємо на свічках 5 хв.</p></details>}

        {catalog.error ? <PeriodAlert title="Не вдалося завантажити список даних" actions={<button onClick={catalog.retry}>Повторити запит</button>}>
          <p>{requestFailure(catalog.error, 'fx-catalog').message}</p></PeriodAlert> : !series && <p role="status">Завантажуємо список даних…</p>}
        {series?.length === 0 && <div className="hypothesis-problem"><div className="hypothesis-note neutral" role="status"><strong>FX-даних ще немає</strong>
          <p>Імпорт у розділі «Дані» поки недоступний, його виконують окремим скриптом.</p></div>
          <div className="study-actions"><button onClick={reload}>Оновити список даних</button></div></div>}
        <div className="hypothesis-choices">
          {!!symbols.length && <label>Інструмент <select aria-label="Інструмент" value={symbol} onChange={e => chooseSymbol(e.target.value)}>
            {symbols.map(item => <option key={item}>{item}</option>)}</select></label>}
          <Choice label="Напрям" value={fields.direction} values={['long', 'short']} name={directionLabel} choose={direction => change({direction})} />
          <Choice label="Таймфрейм" value={fields.zone} values={[300, 3600]} name={zoneLabel} choose={zone => change({zone})} />
        </div>
        <div className="study-fields">
          {(['start', 'end'] as const).map(field => <div key={field}>
            <label>{field === 'start' ? 'Від (UTC)' : 'До (UTC, не включно)'}
              <input ref={node => { inputs.current[field] = node; }} type="datetime-local" value={fields[field]} disabled={!bounds}
                min={bounds ? fxInput(bounds.start) : undefined} max={bounds ? fxInput(bounds.end < RESERVED_START ? bounds.end : RESERVED_START) : undefined}
                aria-invalid={!!bounds && problemId(field) !== null} aria-describedby={problemId(field) ?? 'hypothesis-period-hint hypothesis-reserved-hint'}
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
            Дані {symbol}: {fxDate(bounds.start)} – {fxDate(bounds.end - 1n)} (UTC), період до одного року</p>}
          <p id="hypothesis-reserved-hint" className="hypothesis-hint study-period-note">{reservedYear}</p>
        </div>
        {setup && <details ref={advanced} className="study-advanced hypothesis-section hypothesis-parameters"><summary><strong>Додаткові параметри</strong>
          {wrongParameters.length > 0 ? <span className="study-field-error">Виправте {wrongParameters.length > 1 ? 'поля' : 'поле'} {quoted(wrongParameters.map(f => f.label))}</span> :
            <span>{numbers && changedParameters(setup, fields.zone, numbers) || 'Типові'}</span>}</summary>
          <div className="hypothesis-parameter-grid">{parameters.map(field => {
            const {key, label} = field, value = parameterValue(fields, field), wrong = parameterProblem(field, value);
            return <div key={key}><label>{label}<input ref={node => { inputs.current[key] = node; }} inputMode={field.denominator ? 'text' : 'numeric'} value={value}
              aria-invalid={!!wrong} aria-describedby={`hypothesis-${key}-note`} onChange={e => change({parameters: {...fields.parameters, [key]: e.target.value}})} /></label>
              <p id={`hypothesis-${key}-note`} className={wrong ? 'study-field-error' : 'hypothesis-hint'}>
                {wrong ?? (isWindow(field) ? `= ${barsDuration(Number(value))} · ${field.note}` : field.note)}</p></div>;
          })}</div>
          <div className="hypothesis-parameter-foot"><p className="hypothesis-hint">Swing, старший за 24 год, ціллю не буває.</p>
            <button className="research-text-button" onClick={() => change({parameters: {}})}>Типові значення</button></div>
        </details>}
        {missingSource && <p role="status">Вибрані дані більше недоступні</p>}
        {!!symbols.length && <details className="study-advanced hypothesis-section"><summary><strong>Джерело даних</strong></summary>
          <p className="hypothesis-source"><strong>{source ?? manual ? fxSourceLabel((source ?? manual)!.series_family) : '—'}</strong>
            {!manual && source && <span className="muted">вибрано автоматично</span>}</p>
          <label className="study-check"><input type="radio" name="hypothesis-source" checked={!manual} onChange={() => chooseSource('auto')} /> Автоматично</label>
          {options.map(item => <label className="study-check" key={item.series_id}>
            <input type="radio" name="hypothesis-source" checked={manual === item} onChange={() => chooseSource(item.series_id)} />
            <span>{fxSourceLabel(item.series_family)} · {item.profile.server} · {readableUtc(item.coverage.start_us)} — {readableUtc(item.coverage.end_us)} UTC
              <small className="study-frozen">Серія {item.series_id.slice(0, 11)}… · ревізія {item.revision_id.slice(0, 8)}… · маніфест {item.manifest_sha256.slice(0, 8)}…</small></span>
          </label>)}
          <p className="hypothesis-hint">{fxLimitations}</p>
          <button onClick={reload}>Оновити список даних</button></details>}
      </fieldset>
      <div className="hypothesis-start">
        {problem ? <HypothesisProblem problem={problem} act={act} /> : wrongFields.length > 0 && !preparing && <div className="hypothesis-note error">
          <p role="status">Спершу виправте: {quoted(wrongFields.map(f => f.label))}</p><button onClick={goToProblem}>Перейти до поля</button></div>}
        {launch.storageError && <p role="alert" className="error">{launch.storageError}</p>}
        {preparing ? <><button className="primary" disabled>Готуємо запуск…</button>
          <p className="hypothesis-hint" role="status">Сервер читає дані, це кілька секунд. Повторне натискання не створить другий запуск.</p></> :
          !problem && <><button className="primary" disabled={!body || launch.locked} onClick={() => { if (body) launch.start(body, symbol); }}>Запустити</button>
            <p className="hypothesis-hint">Рік рахується приблизно пів хвилини</p></>}
      </div>
    </section>
    {history}
  </div>;
}

function Choice<T extends string | number>({label, value, values, name, choose}: {
  label: string; value: T; values: readonly T[]; name: (value: T) => string; choose: (value: T) => void;
}) {
  return <div className="hypothesis-field"><span aria-hidden="true">{label}</span><div className="observation-filters" role="group" aria-label={label}>
    {values.map(item => <button type="button" key={item} aria-pressed={value === item} onClick={() => { if (item !== value) choose(item); }}>{name(item)}</button>)}
  </div></div>;
}
