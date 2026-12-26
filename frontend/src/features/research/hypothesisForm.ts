import { contiguous, covers, M1, seriesBounds, TICKS, type FxPeriod, type FxSeries } from '../../api/fxSeries';
import { byTimeframe, denominatorOf, entriesOf, FIRST_SETUP, hypothesisBody, MAX_YEARS, maximumOf, periodStep, RESERVED_START, usualValue, yearEnd, yearRange, zonesOf, type Direction,
  type City, type Condition, type LevelHours, type EntryTimeframe, type HypothesisBody, type HypothesisDetail, type LoadedYear, type SeriesYears, type Setup, type SetupParameter, type Timeframes, type ZoneTimeframe } from '../../api/hypotheses';
import { fxDate, fxInput, timeframeLabels } from './fxPresentation';
import { everyField, type ChosenPlan, type Plan, type PlanParameter, type Uses } from '../../api/hypothesisTrades';
import { hoursField, hoursProblem, levelProblem, requestHours, sameTrades } from './hypothesisEntry';
import { layerFields, requestLayers, type LayerField } from './hypothesisLayers';
import { count, readableUtc } from './presentation';
import { DAY_US, periodOrder } from './studyChecks';

const HOUR_US = 3_600_000_000n;
/** Only hypotheses know candles of eight hours, a week and a month, so the shared list, which the Study form offers whole, has none. */
const ownLabels: Partial<Record<ZoneTimeframe, string>> = {28800: '8 год', 86400: 'день', 604800: 'тиждень', 2592000: 'місяць'};
export const timeframeLabel = (tf: ZoneTimeframe) => ownLabels[tf] ?? timeframeLabels[tf];
/** After «свічок»: «денних свічок». */
export const calendarCandles: Partial<Record<ZoneTimeframe, string>> = {86400: 'денних', 604800: 'тижневих', 2592000: 'місячних'};
const floor = (value: bigint, step: bigint) => value / step * step;
const ceil = (value: bigint, step: bigint) => floor(value + step - 1n, step);

/** One input of the form: a whole number, or a share made of the two parameters that are its halves. */
export type ParameterField = {key: string; label: string; note: string; whole: SetupParameter; denominator: SetupParameter | null};
export function parameterFields(setup: Setup): ParameterField[] {
  const halves = new Set(setup.parameters.map(p => denominatorOf(setup, p)));
  return setup.parameters.filter(p => !halves.has(p)).map(p => {
    const denominator = denominatorOf(setup, p) ?? null;
    // «Тінь: чисельник» and «Тінь: знаменник» are one field, «Тінь».
    return {key: p.name, label: denominator ? p.label.split(':')[0] : p.label, note: p.note, whole: p, denominator};
  });
}
export const isWindow = ({whole}: ParameterField) => whole.name.endsWith('_bars');

/** The times stay while a city is chosen again; without a city the whole day counts. */
export type HoursField = {city: City | null; start: string; end: string};
export const usualHours: HoursField = {city: null, start: '08:00', end: '17:00'};
/** `parameters` holds text as typed, and only for the fields the user has changed; `years: null` stands for every year there is. */
export type HypothesisFields = {
  setup: string; by: 'years' | 'period'; years: number[] | null; start: string; end: string; direction: Direction;
  parameters: Record<string, string>; layers: LayerField[];
  /** `null` only for a setup without plans, or for a request made before there were any. */
  plan: string | null; planParameters: Record<string, string>;
  /** Both count only with a plan; `required` only with a layer. */
  hours: HoursField; required: boolean;
  /** The hours the level is taken from, as typed; `null` for a setup whose level is not from hours. */
  level: LevelHours | null;
} & Timeframes;
export const emptyFields: HypothesisFields = {setup: FIRST_SETUP, by: 'years', years: null, start: '', end: '', direction: 'long',
  zone_tf_s: 300, observation_tf_s: 300, parameters: {}, layers: [], plan: null, planParameters: {}, hours: usualHours, required: false, level: null};
export function newFields(setups: Setup[]): HypothesisFields {
  const setup = setups.find(s => s.current)!;
  return {...emptyFields, setup: setup.id, plan: setup.plans[0]?.id ?? null, level: setup.level_hours};
}
/** One line of the list: a setup ready to run, with the plan of its trade. */
export type SetupChoice = {key: string; setup: Setup; plan: string | null};
export const choiceKey = (setup: string, plan: string | null) => plan === null ? setup : `${setup}|${plan}`;
/**
 * What the form offers: the current version of every setup with each of its plans. An earlier version, or a setup without
 * a plan where it has some, is there only while a request that has it is shown.
 */
export const offeredSetups = (setups: Setup[], chosen: Pick<HypothesisFields, 'setup' | 'plan'>): SetupChoice[] => setups.flatMap(setup => {
  const mine = setup.id === chosen.setup, plans: (string | null)[] = !setup.current ? [] : setup.plans.length ? setup.plans.map(p => p.id) : [null];
  if (mine && !plans.includes(chosen.plan)) plans.push(chosen.plan);
  return plans.map(plan => ({key: choiceKey(setup.id, plan), setup, plan}));
});

/** The two lists of the form are the same pairs: the setups, and the targets of the chosen one. */
export const offeredPlans = (setups: Setup[], chosen: Pick<HypothesisFields, 'setup' | 'plan'>): (string | null)[] =>
  offeredSetups(setups, chosen).filter(({setup}) => setup.id === chosen.setup).map(({plan}) => plan);
/** Another setup keeps the target with its numbers when it has the same one; otherwise it starts with its first. The rest belongs to a setup. */
export function withSetup(setups: Setup[], fields: HypothesisFields, id: string): Partial<HypothesisFields> {
  const next = setups.find(s => s.id === id), kept = !!next?.plans.some(p => p.id === fields.plan), plan = kept ? fields.plan : next?.plans[0]?.id ?? null;
  return {setup: id, plan, planParameters: kept ? fields.planParameters : {}, parameters: {}, level: next?.level_hours ?? null, ...(next ? nextPair(next, plan, fields) : {})};
}
/** Another target keeps everything that belongs to the setup. */
export const withPlan = (setup: Setup, fields: HypothesisFields, plan: string | null): Partial<HypothesisFields> =>
  ({plan, planParameters: {}, ...nextPair(setup, plan, fields)});

// ---- the plan of the trade: its numbers stand next to those of the setup
export const planOf = (setup: Setup | undefined, id: string | null): Plan | null => setup?.known.find(p => p.id === id) ?? null;
export const planValue = (fields: Pick<HypothesisFields, 'planParameters'>, {name, default: usual}: PlanParameter) => fields.planParameters[name] ?? String(usual);
const planNumber = (text: string, {minimum, maximum}: PlanParameter) => {
  const value = text.trim(), number = Number(value);
  return /^-?\d{1,10}$/.test(value) && number >= minimum && number <= maximum ? number : null;
};
export const planProblem = (parameter: PlanParameter, text: string): string | null => planNumber(text, parameter) === null ?
  `Введіть ціле число від ${count(parameter.minimum)} до ${count(parameter.maximum)}.` : null;
/** The plan of the form with every number; null while one is wrong or the catalogue does not have the plan. */
export function chosenPlanOf(fields: Pick<HypothesisFields, 'plan' | 'planParameters'>, setup: Setup | undefined): ChosenPlan | null {
  const plan = planOf(setup, fields.plan);
  if (!plan) return null;
  const numbers = plan.parameters.map(p => [p.name, planNumber(planValue(fields, p), p)] as const);
  return numbers.some(([, value]) => value === null) ? null : {id: plan.id, parameters: Object.fromEntries(numbers) as Record<string, number>};
}
/** One line of the list of targets, in the words of the catalogue: the chosen one has the numbers of the form, the others their usual ones. */
export const targetText = (setup: Setup, id: string | null, chosen: ChosenPlan | null): string => {
  const plan = planOf(setup, id);
  if (id === null) return 'Без плану · результат не в R';
  return plan?.choice.replace(/\{([^}]*)\}/g, (_, name: string) => count(chosen?.parameters[name] ?? plan.parameters.find(p => p.name === name)!.default)) ?? id;
};
/** Where the target is, after «Ціль — »: null when the catalogue does not say it or a number is not valid. */
export function targetPlace(plan: Plan, direction: Direction, chosen: ChosenPlan | null): string | null {
  const place = plan[`target_${direction}`];
  return chosen && place && place.replace(/\{([^}]*)\}/g, (_, name: string) => {
    const {words, minimum} = plan.parameters.find(p => p.name === name)!, value = chosen.parameters[name];
    return words[value - minimum] ?? count(value);
  });
}
/** The numbers the name of the plan does not tell already, when they are not the usual ones. */
export const changedPlan = (setup: Setup, chosen: ChosenPlan | null | undefined): string | null => (planOf(setup, chosen?.id ?? null)?.parameters ?? [])
  .filter(p => chosen!.parameters[p.name] !== p.default && !planOf(setup, chosen!.id)!.short.includes(`{${p.name}}`))
  .map(p => `${p.label} ${count(chosen!.parameters[p.name])}`).join(' · ') || null;
/** The entry timeframe of a new setup timeframe: the same one, or the longest the catalogue allows with it. */
export function entryFor(setup: Setup, zone: ZoneTimeframe, entry: EntryTimeframe): EntryTimeframe {
  const allowed = entriesOf(setup.parameters[0], zone);
  return allowed.includes(entry) ? entry : allowed.at(-1)!;
}
/** The timeframes of the form that another setup can have: only the current versions know days, weeks and months. */
export function pairFor(setup: Setup, {zone_tf_s: zone, observation_tf_s: entry}: Timeframes): Timeframes {
  const zones = zonesOf(setup.parameters[0]), known = zones.includes(zone) ? zone : zones.at(-1)!;
  // While nobody asked for the setup timeframe, the entry could become longer than the remembered one.
  const next = known >= entry ? known : zones.find(tf => entriesOf(setup.parameters[0], tf).includes(entry)) ?? known;
  return {zone_tf_s: next, observation_tf_s: entryFor(setup, next, entry)};
}

// ---- which fields there are: the setup and the plan say what they read, and the form never asks who they are
/** The parameters that say what a Swing is: every setup has the same two. */
const SWING = ['swing_left', 'swing_right'];
/** A field counts when the setup or the plan reads it. Without a plan the target is a Swing. */
export function usesOf(setup: Setup | undefined, id: string | null): Uses {
  const plan = planOf(setup, id);
  if (!setup || id !== null && !plan) return everyField;
  return {setup_timeframe: setup.uses.setup_timeframe || !!plan?.uses.setup_timeframe, swing: setup.uses.swing || !plan || plan.uses.swing};
}
/**
 * The form as it is shown and sent: the entry timeframe stands for a setup timeframe that nothing reads, and the usual Swing
 * for one that nothing reads. The fields themselves keep what was chosen, for the setup or the plan that reads it again.
 */
export function shownFields(fields: HypothesisFields, setup: Setup | undefined): HypothesisFields {
  const uses = usesOf(setup, fields.plan);
  return {...fields, zone_tf_s: uses.setup_timeframe ? fields.zone_tf_s : fields.observation_tf_s,
    parameters: uses.swing ? fields.parameters : Object.fromEntries(Object.entries(fields.parameters).filter(([key]) => !SWING.includes(key)))};
}
export const shownParameters = (setup: Setup, plan: string | null) => {
  const {swing} = usesOf(setup, plan);
  return parameterFields(setup).filter(({key}) => swing || !SWING.includes(key));
};
/** Without a setup timeframe an entry may be any that a setup can be found on as well. */
export function entriesFor(setup: Setup, plan: string | null, zone: ZoneTimeframe): EntryTimeframe[] {
  const [pairs] = setup.parameters;
  return usesOf(setup, plan).setup_timeframe ? entriesOf(pairs, zone) : zonesOf(pairs).flatMap(tf => entriesOf(pairs, tf).filter(entry => entry === tf));
}
/** The timeframes after a choice of a setup or a plan; a setup timeframe that it does not read is only remembered. */
export function nextPair(setup: Setup, plan: string | null, {zone_tf_s, observation_tf_s: entry}: Timeframes): Timeframes {
  if (usesOf(setup, plan).setup_timeframe) return pairFor(setup, {zone_tf_s, observation_tf_s: entry});
  const entries = entriesFor(setup, plan, zone_tf_s);
  return {zone_tf_s, observation_tf_s: entries.includes(entry) ? entry : entries.at(-1)!};
}
/** Whether the usual value depends on the timeframes, so it changes without a touch of the field. */
export const followsTimeframe = ({whole, denominator}: ParameterField) =>
  [whole, denominator].some(p => p && new Set(Object.values(p.default).flatMap(row => Object.values(row!))).size > 1);
export const usualText = ({whole, denominator}: ParameterField, pair: Timeframes) =>
  denominator ? `${usualValue(whole, pair)}/${usualValue(denominator, pair)}` : String(usualValue(whole, pair));
/** The value shown in the field, whether or not it goes into the request. */
export const parameterValue = (fields: Pick<HypothesisFields, keyof Timeframes | 'parameters'>, field: ParameterField) =>
  fields.parameters[field.key] ?? usualText(field, fields);

/** The request a saved run was made with; a number it left to the server is left out again. */
export function savedBody({setup, request}: Pick<HypothesisDetail, 'setup' | 'request'>): HypothesisBody {
  const parameters = Object.fromEntries(Object.entries(request.parameters).filter(([, value]) => value !== null));
  return hypothesisBody({...request, parameters, ...(setup.id === FIRST_SETUP ? {} : {setup: setup.id})});
}
export function fieldsFrom(body: HypothesisBody, setups: Setup[]): HypothesisFields {
  const id = body.setup ?? FIRST_SETUP, setup = setups.find(s => s.id === id), parameters: Record<string, string> = {};
  for (const field of setup ? parameterFields(setup) : []) {
    const halves = [field.whole, field.denominator].filter(p => p !== null), sent = halves.map(p => body.parameters[p.name]);
    if (sent.every(value => value === undefined)) continue;
    const text = halves.map((p, i) => sent[i] ?? usualValue(p, body)).join('/');
    if (halves.some(byTimeframe) || text !== usualText(field, body)) parameters[field.key] = text;
  }
  const planParameters = Object.fromEntries((planOf(setup, body.plan?.id ?? null)?.parameters ?? [])
    .filter(p => body.plan!.parameters[p.name] !== p.default).map(p => [p.name, String(body.plan!.parameters[p.name] ?? p.default)]));
  // A run saved with a setup timeframe that is not asked for any more keeps the numbers it had, not the usual ones of the entry timeframe.
  const plan = body.plan?.id ?? null, shown = usesOf(setup, plan).setup_timeframe ? body : {...body, zone_tf_s: body.observation_tf_s};
  for (const field of setup ? parameterFields(setup) : []) {
    const text = parameters[field.key] ?? usualText(field, body);
    if (text !== usualText(field, shown)) parameters[field.key] = text;
  }
  // Years need no dates of their own: the form offers its usual period when the user asks for one.
  const period = body.years ? {by: 'years', years: body.years, start: '', end: ''} as const :
    {by: 'period', years: null, start: fxInput(BigInt(body.start_us)), end: fxInput(BigInt(body.end_us))} as const;
  return {setup: id, ...period, direction: body.direction, zone_tf_s: body.zone_tf_s, observation_tf_s: body.observation_tf_s, parameters,
    layers: layerFields(body.context), plan, planParameters, hours: hoursField(body.hours), required: !!body.context_required, level: body.level_hours ?? null};
}

const yearStart = (year: number) => yearRange(year).start;
const yearOf = (value: bigint) => new Date(Number(value / 1000n)).getUTCFullYear();
const lastClose = (year: number) => yearRange(year).end;
/** What an ordinary run may use: the reserved year is left out even when its data are loaded. */
function openBounds(series: FxSeries): FxPeriod {
  const {start, end} = seriesBounds(series);
  return {start, end: end < RESERVED_START ? end : RESERVED_START};
}
function lastYear(series: FxSeries): FxPeriod | null {
  const bounds = openBounds(series), first = ceil(bounds.start, DAY_US), last = yearOf(bounds.end - 1n);
  // Data may end an hour or two into a new year; then the year before it is the last one.
  for (const year of [last, last - 1]) {
    const start = first > yearStart(year) ? first : yearStart(year), close = lastClose(year);
    const end = bounds.end < close ? floor(bounds.end, DAY_US) : close;
    if (end - start >= DAY_US) return {start, end};
  }
  return null;
}
/** The last calendar year with data, as much of it as one series holds. Bounds are never merged. */
export function defaultHypothesisPeriod(series: FxSeries[]): FxPeriod | null {
  let best: FxPeriod | null = null;
  for (const item of series) {
    const next = lastYear(item);
    if (!next) continue;
    const later = best ? yearOf(next.start) - yearOf(best.start) : 1;
    if (!best || later > 0 || later === 0 && next.end - next.start > best.end - best.start) best = next;
  }
  if (best || !series.length) return best;
  // Less than a full day of data: offer whole hours, which fit every pair of timeframes.
  const {start, end} = openBounds(series[0]);
  const hours = {start: ceil(start, HOUR_US), end: floor(end, HOUR_US)};
  return hours.start < hours.end ? hours : null;
}

/** The years of one series. Years of different series are never put together. */
export type YearSource = {series: FxSeries; years: LoadedYear[]};
/** A series whose revision has changed between the two answers has no years until the list is read again. */
export const yearSources = (options: FxSeries[], listed: SeriesYears[]): YearSource[] => options.flatMap(series => {
  const found = listed.find(item => item.series_id === series.series_id && item.revision_id === series.revision_id);
  return found?.years.length ? [{series, years: found.years}] : [];
});
export const openYears = ({years}: YearSource) => years.filter(y => !y.reserved).map(y => y.year);
/** The series with the most years names the ones to choose from. */
export const yearBase = (sources: YearSource[]): YearSource | null =>
  sources.reduce<YearSource | null>((best, item) => !best || openYears(item).length > openYears(best).length ? item : best, null);
/** Every year there is, or the ones the user has chosen that are still there. */
export const chosenYears = (chosen: number[] | null, base: YearSource): number[] =>
  chosen === null ? openYears(base).slice(-MAX_YEARS) : openYears(base).filter(year => chosen.includes(year));
const wholeYears = ({years}: YearSource, chosen: number[]) => chosen.every(year => years.some(y => y.year === year && y.whole));
/** Ticks first, then minute bars, as for one period; when no series has all the years whole, the one that offered them. */
export const yearSource = (sources: YearSource[], base: YearSource, chosen: number[]) => sources.find(item => wholeYears(item, chosen)) ?? base;
/** The chosen years that this series does not have whole: the run may stop on them before it starts. */
export const partialYears = ({years}: YearSource, chosen: number[]) => years.filter(y => !y.whole && chosen.includes(y.year)).map(y => y.year);
export const minuteYears = (sources: YearSource[], chosen: number[]) =>
  sources.find(item => item.series.series_family === M1 && chosen.every(year => openYears(item).includes(year)))?.series ?? null;
export const yearsPeriod = (years: number[]): FxPeriod => ({start: yearRange(years[0]).start, end: yearRange(years.at(-1)!).end});
export const yearsProblem = (years: number[]): string | null => !years.length ? 'Виберіть хоча б один рік.' :
  years.length > MAX_YEARS ? `Виберіть щонайбільше ${MAX_YEARS} років.` : null;

/** Ticks that cover the period but were loaded with gaps: never chosen automatically, only offered. */
export const ticksWithGaps = (options: FxSeries[], period: FxPeriod) =>
  options.find(s => s.series_family === TICKS && covers(s, period) && !contiguous(s)) ?? null;

export const reservedYear = '2026 рік відкладено для фінальної перевірки';
export type HypothesisPeriodProblem = {
  field: 'start' | 'end'; title: string | null; text: string; fix?: {label: string; start?: bigint; end?: bigint};
};
export function hypothesisPeriodProblems(period: FxPeriod, pair: Timeframes, bounds: FxPeriod, symbol: string): HypothesisPeriodProblem[] {
  const order = periodOrder(period);
  if (order) return [{field: 'end', title: order.title, text: order.text}];
  if (period.end > RESERVED_START) {
    const end = lastClose(2025);
    return [{field: 'end', title: 'Період зачіпає 2026 рік', text: `${reservedYear}. Виберіть кінець не пізніше 31.12.2025.`,
      fix: {label: 'Поставити 31.12.2025', end, ...(period.start < end ? {} : {start: yearStart(2025)})}}];
  }
  const step = periodStep(pair), entry = pair.observation_tf_s;
  const uneven = (['start', 'end'] as const).filter(field => period[field] % step).map(field => ({field, title: null,
    text: pair.zone_tf_s >= 3600 ? `Для таймфрейму ${timeframeLabel(pair.zone_tf_s)} вкажіть цілу годину, наприклад 10:00.` :
      `Час має ділитися на ${timeframeLabel(entry)}, наприклад 10:${String(entry / 60).padStart(2, '0')}.`}));
  if (uneven.length) return uneven;
  if (period.end > bounds.end) {
    const end = floor(bounds.end, step);
    return [{field: 'end', title: 'Період поза даними',
      text: `Дані ${symbol} закінчуються ${fxDate(bounds.end - 1n)}. Виберіть кінець не пізніше ${readableUtc(String(end))} (UTC).`,
      fix: {label: 'Поставити кінець даних', end}}];
  }
  if (period.start < bounds.start) {
    const start = ceil(bounds.start, step);
    return [{field: 'start', title: 'Період поза даними',
      text: `Дані ${symbol} починаються ${fxDate(bounds.start)}. Виберіть початок не раніше ${readableUtc(String(start))} (UTC).`,
      fix: {label: 'Поставити початок даних', start}}];
  }
  const limit = yearEnd(period.start);
  return period.end <= limit ? [] : [{field: 'end', title: 'Період довший за рік', text: 'Свій період може тривати щонайбільше один рік.',
    fix: {label: 'Скоротити до року', end: limit}}];
}

const integerIn = (value: string, p: SetupParameter, {zone_tf_s}: Timeframes) => {
  const text = value.trim(), number = Number(text);
  return /^\d{1,10}$/.test(text) && number >= p.minimum && number <= maximumOf(p, zone_tf_s) ? number : null;
};
/** The request values behind one field; null while the text is wrong. */
function parsed({whole, denominator}: ParameterField, value: string, pair: Timeframes): Record<string, number> | null {
  if (!denominator) {
    const number = integerIn(value, whole, pair);
    return number === null ? null : {[whole.name]: number};
  }
  const [above, below, extra] = value.split('/'), n = integerIn(above, whole, pair), d = integerIn(below ?? '', denominator, pair);
  return n !== null && d !== null && extra === undefined && n <= d ? {[whole.name]: n, [denominator.name]: d} : null;
}
export const parameterProblem = (field: ParameterField, value: string, pair: Timeframes): string | null => parsed(field, value, pair) ? null : field.denominator
  ? 'Введіть частку від 0/1 до 1/1, наприклад 1/2.' : `Введіть ціле число від ${count(field.whole.minimum)} до ${count(maximumOf(field.whole, pair.zone_tf_s))}.`;
export const quoted = (labels: string[]) => labels.map(label => `«${label}»`).join(', ');

/** What differs from the usual values of this pair of timeframes, named by the catalogue; null when nothing does. A field that nothing reads changes nothing. */
export function changedParameters(setup: Setup, pair: Timeframes, values: Record<string, number | null>, plan: string | null = null): string | null {
  const changed = shownParameters(setup, plan).flatMap(({label, whole, denominator}) => {
    const usual = usualValue(whole, pair), value = values[whole.name] ?? usual;
    if (!denominator) return value === usual ? [] : [`${label} ${count(value)}`];
    const usualBelow = usualValue(denominator, pair), below = values[denominator.name] ?? usualBelow;
    return value * usualBelow === below * usual ? [] : [`${label} ${value}/${below}`];
  });
  return changed.length ? changed.join(' · ') : null;
}
/** Every parameter of the form as numbers; null while any of them is wrong. */
export function parameterNumbers(fields: HypothesisFields, setup: Setup): Record<string, number> | null {
  const all: Record<string, number> = {};
  for (const field of parameterFields(setup)) {
    const values = parsed(field, parameterValue(fields, field), fields);
    if (!values) return null;
    Object.assign(all, values);
  }
  return all;
}
/** Every parameter a request stands for: what it leaves out, the server takes from the usual values. */
export const resolvedParameters = (setup: Setup, body: Pick<HypothesisBody, 'parameters' | keyof Timeframes>): Record<string, number> =>
  Object.fromEntries(setup.parameters.map(p => [p.name, body.parameters[p.name] ?? usualValue(p, body)]));
/** A final check may differ from its first run only in the period and in a newer revision of the same series. */
export function sameRules(body: HypothesisBody, {setup, request, spec}: Pick<HypothesisDetail, 'setup' | 'request' | 'spec'>): boolean {
  const values = resolvedParameters(setup, body);
  return (body.setup ?? FIRST_SETUP) === setup.id && Object.keys(body.parameters).every(name => name in values) &&
    setup.parameters.every(p => values[p.name] === spec.parameters[p.name]) && sameTrades(body, request) &&
    (['direction', 'zone_tf_s', 'observation_tf_s', 'series_family', 'series_id'] as const).every(name => body[name] === request[name]);
}
/** Null while any field is wrong: an invalid form is never a request. */
export function hypothesisRequest(chosen: HypothesisFields, setup: Setup, source: FxSeries, period: FxPeriod, years?: number[], conditions: Condition[] = []): HypothesisBody | null {
  const fields = shownFields(chosen, setup);
  const parameters = parameterNumbers(fields, setup), layers = requestLayers(fields.layers, conditions);
  const plan = chosenPlanOf(fields, setup);
  if (!parameters || !layers || fields.plan !== null && !plan || plan && hoursProblem(fields.hours, fields.observation_tf_s) ||
    fields.level && levelProblem(fields.level, fields.observation_tf_s)) return null;
  const hours = plan && requestHours(fields.hours);
  // The server chooses a value that depends on the timeframe until the user does.
  for (const {key, whole, denominator} of parameterFields(setup)) {
    if (fields.parameters[key] === undefined) for (const p of [whole, denominator]) if (p && byTimeframe(p)) delete parameters[p.name];
  }
  const {series_family, series_id, revision_id, manifest_sha256} = source;
  return hypothesisBody({
    series_family, series_id, revision_id, manifest_sha256, start_us: String(period.start), end_us: String(period.end),
    direction: fields.direction, zone_tf_s: fields.zone_tf_s, observation_tf_s: fields.observation_tf_s, parameters,
    // The first setup stays unnamed, as in every request saved before there was a choice.
    ...(setup.id === FIRST_SETUP ? {} : {setup: setup.id}), ...(years ? {years} : {}), ...(layers.length ? {context: layers} : {}), ...(plan ? {plan} : {}),
    ...(hours ? {hours} : {}), ...(plan && layers.length && fields.required ? {context_required: true} : {}), ...(fields.level ? {level_hours: fields.level} : {}),
  });
}
