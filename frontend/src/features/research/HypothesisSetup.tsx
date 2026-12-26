import { useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { autoSource, candidates, covers, seriesBounds, streamedFxSeries, TICKS, type FxPeriod } from '../../api/fxSeries';
import { ApiError } from '../../api/client';
import { hypothesisTrials, hypothesisYears, longLife, RESERVED_START, zonesOf, type EntryTimeframe, type HypothesisBody, type SeriesYears, type Setup, type Timeframes, type ZoneTimeframe } from '../../api/hypotheses';
import { utcInput } from '../../api/studyJobs';
import { allSeriesBounds, fxDate, fxInput, fxLimitations, fxSourceLabel, tradeLimitations } from './fxPresentation';
import { changedParameters, changedPlan, chosenPlanOf, chosenYears, defaultHypothesisPeriod, entriesFor, entryFor, fieldsFrom, hypothesisPeriodProblems, hypothesisRequest, minuteYears, newFields, offeredPlans, partialYears,
  parameterNumbers, parameterProblem, parameterValue, planOf, planProblem, planValue, quoted, reservedYear, shownFields, shownParameters, ticksWithGaps, timeframeLabel, usesOf, yearBase, yearSource, yearSources, yearsPeriod,
  yearsProblem, targetPlace, targetText, withPlan, withSetup, type HypothesisFields } from './hypothesisForm';
import type { HypothesisLaunch } from './hypothesisLaunch';
import { Choice } from './HypothesisChoice';
import { hoursProblem, levelProblem } from './hypothesisEntry';
import { hoursInput, HoursField, levelInput, LevelHoursField } from './HypothesisHoursField';
import { Conditions, droppedText, keptLayers, layerProblem } from './hypothesisLayers';
import { layerInput, LayersField } from './HypothesisLayerFields';
import { conflictingLaunch, damagedRequest, directionLabel, EARLIER, formationName, LEVEL_HOURS, PARTIAL, partialShort, spreadText, triedBefore, followingUsual, gappedTicks, movedText, parameterHint, rejectedFinal, rejectedLaunch, stepsOf, unknownLaunch, unknownSetup, yearsCount,
  type HypothesisAction } from './hypothesisPresentation';
import { FinalLaunch } from './HypothesisFinal';
import { HypothesisProblem } from './HypothesisProblem';
import { HypothesisProgress } from './HypothesisProgress';
import { YearsField } from './HypothesisYears';
import { requestFailure } from './LoadFailure';
import { DISCLAIMER } from './hypothesisResultText';
import { PeriodAlert } from './PeriodAlert';
import { readableUtc } from './presentation';
import { useRead } from './read';

/** Both answers describe the same files, so they are read together; without the years a period can still be chosen. */
async function readData(signal: AbortSignal) {
  const years = hypothesisYears(signal).then((value): SeriesYears[] | null => value, (error: unknown) => {
    if (error instanceof ApiError && error.status === 401) throw error;
    return null;
  });
  const [series, listed] = await Promise.all([streamedFxSeries(signal), years]);
  return {series, listed};
}

/** What a result asks of the form: the settings of its run, or only the choice of a setup. */
export type Asked = {body: HypothesisBody; symbol: string} | {body: null};
export function HypothesisSetup({setups, launch, asked, taken, latest, visible, version, refreshHistory, open, sessionLost}: {
  setups: Setup[]; launch: HypothesisLaunch; asked: Asked | null; taken: () => void; latest: ReactNode; visible: boolean;
  /** Grows with every saved run, so the number of checks is read again. */
  version: number; refreshHistory: () => void; open: (id: string) => void; sessionLost: (error: unknown) => void;
}) {
  const [catalogVersion, reloadCatalog] = useState(0);
  const catalog = useRead(readData, String(catalogVersion), sessionLost);
  const trials = useRead(hypothesisTrials, visible ? String(version) : null, sessionLost);
  const [fields, setFields] = useState<HypothesisFields>(() => newFields(setups));
  const [chosenSymbol, setSymbol] = useState(''), [mode, setMode] = useState('auto');
  const [missingSource, setMissingSource] = useState(false), [moved, setMoved] = useState(''), [dropped, setDropped] = useState('');
  const [focus, setFocus] = useState<{target: 'period' | 'form' | 'setup'} | null>(null);
  const [repeated, setRepeated] = useState<number[] | null>(null);
  const heading = useRef<HTMLHeadingElement>(null), advanced = useRef<HTMLDetailsElement>(null), larger = useRef<HTMLDetailsElement>(null), window = useRef<HTMLDetailsElement>(null);
  const conditions = useContext(Conditions);
  const inputs = useRef<Record<string, HTMLElement | null>>({});
  useEffect(() => { if (focus) (focus.target === 'setup' ? inputs.current.setup : focus.target === 'period' ? inputs.current[byYears ? 'years' : 'start'] : heading.current)?.focus(); }, [focus]);

  const setup = setups.find(s => s.id === fields.setup), parameters = setup ? shownParameters(setup, fields.plan) : [];
  // Everything below reads the form as it is sent: a field that nothing uses has its usual value there.
  const shown = shownFields(fields, setup), uses = usesOf(setup, fields.plan);
  const plan = planOf(setup, fields.plan), planNumbers = chosenPlanOf(fields, setup), about = plan && setup?.formation, place = plan && targetPlace(plan, fields.direction, planNumbers);
  const series = catalog.data?.series, listed = catalog.data?.listed ?? null, byYears = fields.by === 'years';
  const symbols = [...new Set(series?.map(s => s.profile.symbol))].sort();
  const symbol = symbols.includes(chosenSymbol) ? chosenSymbol : symbols[0] ?? '';
  const options = candidates(series ?? [], symbol);
  const manual = options.find(s => s.series_id === mode);
  const bounds = manual ? seriesBounds(manual) : allSeriesBounds(options);
  let period: FxPeriod | null = null;
  try { period = {start: BigInt(utcInput(fields.start)), end: BigInt(utcInput(fields.end))}; }
  catch { /* the date inputs may be incomplete */ }
  const auto = period ? autoSource(options, symbol, period) : null;
  // With years the list comes from one series, and the run uses one series too.
  const offered = byYears && listed ? yearSources(manual ? [manual] : options, listed) : [], base = yearBase(offered);
  const years = base ? chosenYears(fields.years, base) : [], wrongYears = base ? yearsProblem(years) : null;
  const used = base && years.length ? yearSource(offered, base, years) : null, ofYears = used?.series ?? null, partial = byYears && used ? partialYears(used, years) : [];
  const goneYears = base ? (repeated ?? []).filter(year => !years.includes(year)) : [];
  const source = byYears ? ofYears : period && manual ? (covers(manual, period) ? manual : null) : auto?.source ?? null;
  const issues = !byYears && period && bounds ? hypothesisPeriodProblems(period, shown, bounds, symbol) : [];
  const uncovered = !!(!byYears && period && bounds && !issues.length && !source);
  const gapped = uncovered && !manual ? ticksWithGaps(options, period!) : null, gap = uncovered && !gapped;
  const body = !setup || !source ? null : byYears ? wrongYears ? null : hypothesisRequest(fields, setup, source, yearsPeriod(years), years, conditions) :
    period && !issues.length ? hypothesisRequest(fields, setup, source, period, undefined, conditions) : null;
  const m1 = source?.series_family !== TICKS ? null : byYears ? minuteYears(yearSources(options, listed ?? []), years) : auto?.m1 ?? null;

  // Only the server's own refusal opens the form again, and the first change lets the refused request go.
  const attempt = launch.attempt, frozen = launch.locked && attempt?.state !== 'rejected';
  const edit = (apply: () => void) => { if (!launch.locked || launch.leave()) { setRepeated(null); apply(); } };
  const setPeriod = (next: FxPeriod | null) =>
    setFields(f => ({...f, start: next ? fxInput(next.start) : '', end: next ? fxInput(next.end) : ''}));
  const change = (next: Partial<HypothesisFields>) => edit(() => setFields(f => ({...f, ...next})));
  // Any setup of the catalogue names the pairs; without the chosen one nothing can be started anyway.
  const {zone_tf_s: zone, observation_tf_s: entry} = shown, known = setup ?? setups[0];
  /** Every choice that can move something else goes through here, so nothing moves without a word. `chosen` is the timeframe the user chose. */
  const choose = (next: Partial<HypothesisFields>, chosen?: keyof Timeframes) => edit(() => {
    const to = {...fields, ...next}, its = setups.find(s => s.id === to.setup), tf = shownFields(to, its).zone_tf_s;
    // A layer has to stay larger than the setup, and only the setups with a long life have layers.
    const {kept, dropped: lost} = keptLayers(fields.layers, tf), layers = its && longLife(its) ? kept : [];
    setDropped(droppedText(lost, tf, usesOf(its, to.plan).setup_timeframe ? 'setup' : 'entry'));
    setMoved(movedText(setups, fields, to, chosen));
    setFields({...to, layers, required: fields.required && layers.length > 0});
  });
  const chooseZone = (next: ZoneTimeframe) => choose({zone_tf_s: next, observation_tf_s: entryFor(known, next, entry)}, 'zone_tf_s');
  const chooseEntry = (next: EntryTimeframe) => choose({observation_tf_s: next}, 'observation_tf_s');
  const chooseSymbol = (next: string) => edit(() => {
    setSymbol(next); setMode('auto'); setMissingSource(false); setFields(f => ({...f, years: null}));
    setPeriod(defaultHypothesisPeriod(candidates(series ?? [], next)));
  });
  const chooseBy = (by: HypothesisFields['by']) => edit(() => {
    setFields(f => ({...f, by}));
    if (by === 'period' && !fields.start && !fields.end) setPeriod(defaultHypothesisPeriod(manual ? [manual] : options));
    // The button that was pressed is gone with the fields it belongs to.
    setFocus({target: 'period'});
  });
  const chooseSource = (id: string) => edit(() => { setMissingSource(false); setMode(id); });
  const reload = () => edit(() => reloadCatalog(n => n + 1));

  /** The series the form would pick by itself for the years it shows. */
  const autoYears = () => {
    const every = yearSources(options, listed ?? []), first = yearBase(every);
    return first ? yearSource(every, first, fields.years ?? []).series.series_id : undefined;
  };
  // A request restored from this tab is shown exactly as it was sent; a final check never enters the form.
  const final = launch.intent?.body.final_of ? launch.intent : null, request = final ? null : launch.intent;
  const fill = (sent: HypothesisBody, symbol: string) => {
    setFields(fieldsFrom(sent, setups)); setMoved(''); setDropped(''); setSymbol(symbol); setMode(sent.series_id); setMissingSource(false);
  };
  useEffect(() => {
    if (!request || body && JSON.stringify(body) === JSON.stringify(request.body)) return;
    fill(request.body, request.symbol); setRepeated(null);
  }, [request?.key]);
  // A saved run lends its settings; the same data stay chosen, so that only the user's change makes a difference.
  useEffect(() => {
    if (!asked) return;
    if (asked.body) {
      fill(asked.body, asked.symbol); setRepeated(asked.body.years ?? []);
      if (series && !series.some(s => s.series_id === asked.body.series_id)) { setMode('auto'); setMissingSource(true); }
    }
    setFocus({target: asked.body ? 'form' : 'setup'});
    taken();
  }, [asked]);
  // These corrections follow the data, not the user, so they never touch a stored request.
  useEffect(() => {
    if (!series) return;
    const lost = mode !== 'auto' && !manual;
    if (lost) { setMode('auto'); setMissingSource(true); }
    else if (request && mode === (byYears && listed ? autoYears() : auto?.source?.series_id)) setMode('auto');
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
    edit(() => setFocus({target: action === 'period' || action === 'years' ? 'period' : 'form'}));
  };

  const preparing = attempt?.state === 'preparing', inProgress = launch.id !== null;
  const problem = launch.damaged ? damagedRequest : !attempt || preparing ? null :
    attempt.state === 'conflict' ? conflictingLaunch : attempt.state === 'unknown' ? unknownLaunch(attempt.error) :
      final ? rejectedFinal(attempt.error) : rejectedLaunch(attempt.error, !!m1);
  const issueOf = (field: 'start' | 'end') => issues.find(issue => issue.field === field);
  const problemId = (field: 'start' | 'end') => issueOf(field) || !fields[field] ? `hypothesis-${field}-problem` : gap ? 'hypothesis-gap-problem' : null;
  const wrongParameters = parameters.filter(field => parameterProblem(field, parameterValue(shown, field), shown));
  const wrongPlan = (plan?.parameters ?? []).filter(p => planProblem(p, planValue(fields, p))).map(p => ({key: `plan-${p.name}`, label: p.label}));
  const wrongLayers = fields.layers.flatMap((layer, i) => layerProblem(layer, conditions) ? [{key: layerInput(i), label: 'Старший таймфрейм'}] : []).slice(0, 1);
  const wrongTime = plan && hoursProblem(fields.hours, entry), wrongHours = wrongTime ? [{key: hoursInput(wrongTime.field), label: 'Години входу'}] : [];
  const wrongLevel = fields.level && levelProblem(fields.level, entry), wrongLevels = wrongLevel ? [{key: levelInput(wrongLevel.field), label: LEVEL_HOURS}] : [];
  const wrongPeriod = ([['start', 'Від'], ['end', 'До']] as const).filter(([key]) => bounds && problemId(key) !== null).map(([key, label]) => ({key, label}));
  const wrongFields = [...wrongLevels, ...(!byYears ? wrongPeriod : wrongYears ? [{key: 'years', label: 'Роки'}] : []), ...wrongHours, ...wrongLayers, ...wrongParameters, ...wrongPlan];
  const wrongRules = [...wrongParameters, ...wrongPlan];
  const goToProblem = () => {
    const [{key}] = wrongFields;
    const block = wrongHours.some(h => h.key === key) ? window.current : wrongLayers.some(l => l.key === key) ? larger.current : wrongRules.some(r => r.key === key) ? advanced.current : null;
    if (block) block.open = true;
    inputs.current[key]?.focus();
  };
  const numbers = setup && parameterNumbers(shown, setup);
  const changed = numbers && [changedParameters(setup, shown, numbers), changedPlan(setup, planNumbers)].filter(Boolean).join(' · ');
  const following = setup && followingUsual(setup, fields);
  const tried = trials.data && (trials.data.setups.find(s => s.setup === fields.setup)?.variants ?? 0), shownSource = source ?? manual;
  const ownPeriod = <button type="button" className="research-text-button" onClick={() => chooseBy('period')}>Свій період</button>;
  const entryField = <label className="hypothesis-entry">Таймфрейм входу <select value={entry} aria-describedby="hypothesis-entry-note" onChange={e => chooseEntry(Number(e.target.value) as EntryTimeframe)}>
    {entriesFor(known, fields.plan, zone).map(tf => <option key={tf} value={tf}>{timeframeLabel(tf)}</option>)}</select></label>;

  return <div className="study-layout hypothesis-layout">
    {inProgress && <HypothesisProgress setups={setups} launch={launch} m1={!!m1} act={act} open={open} />}
    {final && !inProgress && <FinalLaunch setups={setups} intent={final} problem={problem} act={act} storageError={launch.storageError} />}
    <section className="research-panel study-form hypothesis-form" aria-label="Нова перевірка" hidden={inProgress || !!final}>
      <h3 ref={heading} tabIndex={-1} aria-describedby={repeated ? 'hypothesis-repeated' : undefined}>Нова перевірка</h3>
      {repeated && <p id="hypothesis-repeated" className="hypothesis-hint">Тут налаштування відкритого запуску. Змініть одне й запустіть.{
        base && goneYears.length > 0 && ` Цих років у даних уже немає: ${goneYears.join(', ')}.`}</p>}
      <fieldset disabled={frozen}><legend className="sr-only">Сетап, дані й період</legend>
        <div className="hypothesis-choices">
          <label>Сетап <select ref={node => { inputs.current.setup = node; }} value={fields.setup} aria-describedby="hypothesis-setup-note" onChange={e => choose(withSetup(setups, fields, e.target.value))}>
            {!setup && <option value={fields.setup}>{fields.setup}</option>}
            {setups.filter(s => s.current || s === setup).map(({id}) => <option key={id} value={id}>{formationName(setups, id)}</option>)}</select></label>
          {setup && <label>Ціль <select value={fields.plan ?? ''} onChange={e => choose(withPlan(setup, fields, e.target.value || null))}>
            {offeredPlans(setups, fields).map(id => <option key={id ?? ''} value={id ?? ''}>{targetText(setup, id, id === fields.plan ? planNumbers : null)}</option>)}</select></label>}
        </div>
        <div id="hypothesis-setup-note">
          <p className={setup ? undefined : 'study-field-error'}>{!setup ? unknownSetup + '.' : plan && setup.formation ? setup.formation[`entry_${fields.direction}`] : setup.description}</p>
          {plan && setup?.formation && <p><strong>Стоп</strong> — {setup.formation.stop}</p>}
          {place && <p><strong>Ціль</strong> — {place}</p>}</div>
        {setup && !setup.current && <p className="hypothesis-hint">Це {EARLIER}: запуск повторить їх без змін. Для нових виберіть сетап без цієї позначки.</p>}
        {setup && <details className="hypothesis-details hypothesis-how"><summary>Як працює сетап і вихід з угоди</summary>
          {about && <p>{about.description}</p>}
          <ol className="hypothesis-sequence">{stepsOf(setup, !!plan).map(({state, name, note}) => <li key={state}><strong>{name}</strong><span>{note}</span></li>)}
            {plan && <li><strong>Угода</strong><span>{plan.description}</span></li>}</ol>
          <p className="hypothesis-hint">{!setup.uses.setup_timeframe ? `${fields.level ? 'Рівень беремо із заданих годин. ' : ''}Усі кроки перевіряємо на свічках ${timeframeLabel(entry)}.${uses.setup_timeframe ? ' Таймфрейм сетапу потрібен лише для цілі.' : ''}` :
            `Перший крок шукаємо на свічках ${timeframeLabel(zone)}, решту перевіряємо на свічках ${timeframeLabel(entry)}.`}</p></details>}

        {catalog.error ? <PeriodAlert title="Не вдалося завантажити список даних" actions={<button onClick={catalog.retry}>Повторити запит</button>}>
          <p>{requestFailure(catalog.error, 'fx-catalog').message}</p></PeriodAlert> : !series && <p role="status">Завантажуємо список даних…</p>}
        {series?.length === 0 && <div className="hypothesis-problem"><div className="hypothesis-note neutral" role="status"><strong>FX-даних ще немає</strong>
          <p>Імпортуйте хвилинні бари MT5 у розділі «Дані».</p></div>
          <div className="study-actions"><button onClick={reload}>Оновити список даних</button></div></div>}
        <div className="hypothesis-choices">
          {!!symbols.length && <label>Валютна пара <select value={symbol} onChange={e => chooseSymbol(e.target.value)}>
            {symbols.map(item => <option key={item}>{item}</option>)}</select></label>}
          <Choice label="Напрям" value={fields.direction} values={['long', 'short']} name={directionLabel} choose={direction => change({direction})} />
          {uses.setup_timeframe && <label>Таймфрейм сетапу <select value={zone} onChange={e => chooseZone(Number(e.target.value) as ZoneTimeframe)}>
            {zonesOf(known.parameters[0]).map(tf => <option key={tf} value={tf}>{timeframeLabel(tf)}</option>)}</select></label>}
          {!fields.level && entryField}
        </div>
        {fields.level && <div className="hypothesis-level-row"><LevelHoursField hours={fields.level} direction={fields.direction} entry={entry} inputs={inputs} choose={level => change({level})} />{entryField}</div>}
        <div id="hypothesis-entry-note">
          <p role="status" className="hypothesis-lowered">{moved}</p>
          {setup && longLife(setup) ? <p className="hypothesis-hint">До входу сетап чекає і через вихідні та свята. {plan?.through_close ? 'Угода триває й через закриття ринку.' : 'Відкритий вхід завершується, коли ринок закривається.'}</p> :
            zone > 3600 && <p className="hypothesis-hint">Закриття ринку на вихідні чи свято завершує випадок, навіть якщо час очікування ще не вийшов.</p>}
          {fields.level && uses.setup_timeframe && <p className="hypothesis-hint">День, тиждень і місяць для цього сетапу недоступні: рівень діє лише до кінця таких самих годин наступного торгового дня.</p>}
          {zone >= 604800 && <p className="hypothesis-hint">За рік буде небагато випадків. Дивіться кілька років разом.</p>}
          {entry === 3600 && <p className="hypothesis-hint">Для порівняння з випадковими входами потрібно понад 100 торгових днів: свічка 1 год тієї самої години буває лише раз на день.</p>}
        </div>
        {byYears && !!symbols.length && <>
          {!listed ? <PeriodAlert title="Не вдалося завантажити список років" actions={<><button onClick={catalog.retry}>Повторити запит</button>{ownPeriod}</>}>
            <p>Можна вибрати свій період.</p></PeriodAlert> :
            base ? <YearsField years={base.years} chosen={years} problem={wrongYears} choose={next => change({years: next})} first={node => { inputs.current.years = node; }}>{ownPeriod}</YearsField> :
              <><p role="status">У цих даних немає жодного року. Оновіть список даних або виберіть свій період.</p>{ownPeriod}</>}
          <p className="hypothesis-hint">{reservedYear}.</p></>}
        {!byYears && <div className="study-fields" role="group" aria-label="Свій період">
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
          <p id="hypothesis-reserved-hint" className="hypothesis-hint study-period-note">{reservedYear}.</p>
          {!!symbols.length && <button type="button" className="research-text-button study-period-note" onClick={() => chooseBy('years')}>Повернутися до років</button>}
        </div>}
        {plan && <HoursField hours={fields.hours} entry={entry} block={window} inputs={inputs} choose={hours => change({hours})} />}
        {setup && longLife(setup) && conditions.length > 0 && <LayersField layers={fields.layers} zone={zone} dropped={dropped} block={larger} inputs={inputs}
          required={plan ? fields.required : null} require={required => change({required})}
          choose={layers => edit(() => { setDropped(''); setFields(f => ({...f, layers, required: f.required && layers.length > 0})); })} />}
        {setup && <details ref={advanced} className="study-advanced hypothesis-section hypothesis-parameters"><summary><strong>Додаткові параметри</strong>
          {wrongRules.length > 0 ? <span className="study-field-error">Виправте {wrongRules.length > 1 ? 'поля' : 'поле'} {quoted(wrongRules.map(f => f.label))}</span> :
            <span>{[changed ? following ? `${changed} · решта типові` : changed : 'Типові', following].filter(Boolean).join(' · ')}</span>}</summary>
          <div className="hypothesis-parameter-grid">{parameters.map(field => {
            const {key, label} = field, value = parameterValue(shown, field), wrong = parameterProblem(field, value, shown);
            return <div key={key}><label>{label}<input ref={node => { inputs.current[key] = node; }} inputMode={field.denominator ? 'text' : 'numeric'} value={value}
              aria-invalid={!!wrong} aria-describedby={`hypothesis-${key}-note`} onChange={e => change({parameters: {...fields.parameters, [key]: e.target.value}})} /></label>
              <p id={`hypothesis-${key}-note`} className={wrong ? 'study-field-error' : 'hypothesis-hint'}>
                {wrong ?? parameterHint(field, value, shown)}</p></div>;
          })}{plan?.parameters.map(parameter => {
            const {name, label, note} = parameter, key = `plan-${name}`, value = planValue(fields, parameter), wrong = planProblem(parameter, value);
            return <div key={key}><label>{label}<input ref={node => { inputs.current[key] = node; }} inputMode="numeric" value={value} aria-invalid={!!wrong}
              aria-describedby={`hypothesis-${key}-note`} onChange={e => change({planParameters: {...fields.planParameters, [name]: e.target.value}})} /></label>
              <p id={`hypothesis-${key}-note`} className={wrong ? 'study-field-error' : 'hypothesis-hint'}>{wrong ?? note}</p></div>;
          })}</div>
          <div className="hypothesis-parameter-foot">{!plan && <p className="hypothesis-hint">Swing, старший за 24 год, ціллю не буває.</p>}
            <button className="research-text-button" onClick={() => change({parameters: {}, planParameters: {}})}>Типові значення</button></div>
        </details>}
        {missingSource && <p role="status">Вибрані дані більше недоступні</p>}
        {!!symbols.length && <details className="study-advanced hypothesis-section hypothesis-parameters"><summary><strong>Джерело даних</strong>
          <span>{partial.length ? partialShort(partial) : shownSource ? `${fxSourceLabel(shownSource.series_family)} · ${spreadText(!!plan)}` : '—'}</span></summary>
          {partial.length > 0 && <p>{PARTIAL}</p>}
          {byYears && <p className="hypothesis-hint">Кожен рік рахується окремо, з 1 січня до 31 грудня, 22:00 UTC.</p>}
          <p className="hypothesis-source"><strong>{shownSource ? fxSourceLabel(shownSource.series_family) : '—'}</strong>
            {!manual && source && <span className="muted">вибрано автоматично</span>}</p>
          <label className="study-check"><input type="radio" name="hypothesis-source" checked={!manual} onChange={() => chooseSource('auto')} /> Автоматично</label>
          {options.map(item => <label className="study-check" key={item.series_id}>
            <input type="radio" name="hypothesis-source" checked={manual === item} onChange={() => chooseSource(item.series_id)} />
            <span>{fxSourceLabel(item.series_family)} · {item.profile.server} · {readableUtc(item.coverage.start_us)} — {readableUtc(item.coverage.end_us)} UTC
              <small className="study-frozen">Серія {item.series_id.slice(0, 11)}… · ревізія {item.revision_id.slice(0, 8)}… · маніфест {item.manifest_sha256.slice(0, 8)}…</small></span>
          </label>)}
          <p className="hypothesis-hint">{plan ? tradeLimitations : fxLimitations}</p>
          <button onClick={reload}>Оновити список даних</button></details>}
      </fieldset>
      <div className="hypothesis-start">
        {problem ? <HypothesisProblem problem={problem} act={act} /> : wrongFields.length > 0 && !preparing && <div className="hypothesis-note error">
          <p role="status">Спершу виправте: {quoted(wrongFields.map(f => f.label))}</p><button onClick={goToProblem}>Перейти до поля</button></div>}
        {launch.storageError && <p role="alert" className="error">{launch.storageError}</p>}
        {preparing ? <><button className="primary" disabled>Готуємо запуск…</button>
          <p className="hypothesis-hint" role="status">Сервер читає дані, це кілька секунд. Повторне натискання не створить другий запуск.</p></> :
          !problem && <><button className="primary" disabled={!body || launch.locked} onClick={() => { if (body) launch.start(body, symbol); }}>Запустити</button>
            <p className="hypothesis-hint">{byYears && years.length > 1 ? `${yearsCount(years.length)} по черзі, кожен рахується` : 'Рік рахується'} приблизно {entry === 60 ? 'хвилину' : 'пів хвилини'}</p>
            {trials.error ? <p className="hypothesis-hint">Кількість перевірок прочитати не вдалося.</p> : tried !== null && tried !== undefined && setup && <p className="hypothesis-hint">{triedBefore(tried)}</p>}</>}
      </div>
    </section>
    {latest}
    <p className="hypothesis-hint hypothesis-disclaimer">{DISCLAIMER}</p>
  </div>;
}
