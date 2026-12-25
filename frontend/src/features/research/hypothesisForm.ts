import { contiguous, covers, M1, seriesBounds, TICKS, type FxPeriod, type FxSeries } from '../../api/fxSeries';
import { byTimeframe, denominatorOf, entriesOf, FIRST_SETUP, hypothesisBody, MAX_YEARS, maximumOf, periodStep, RESERVED_START, usualValue, yearEnd, yearRange, zonesOf, type Direction,
  type Condition, type EntryTimeframe, type HypothesisBody, type HypothesisDetail, type LoadedYear, type SeriesYears, type Setup, type SetupParameter, type Timeframes, type ZoneTimeframe } from '../../api/hypotheses';
import { fxDate, fxInput, timeframeLabels } from './fxPresentation';
import { layerFields, requestLayers, sameLayers, type LayerField } from './hypothesisLayers';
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

/** `parameters` holds text as typed, and only for the fields the user has changed; `years: null` stands for every year there is. */
export type HypothesisFields = {
  setup: string; by: 'years' | 'period'; years: number[] | null; start: string; end: string; direction: Direction;
  parameters: Record<string, string>; layers: LayerField[];
} & Timeframes;
export const emptyFields: HypothesisFields = {setup: FIRST_SETUP, by: 'years', years: null, start: '', end: '', direction: 'long',
  zone_tf_s: 300, observation_tf_s: 300, parameters: {}, layers: []};
export const newFields = (setups: Setup[]): HypothesisFields => ({...emptyFields, setup: setups.find(s => s.current)!.id});
/** What the form offers: the current version of every setup, and an earlier one only while a request that has it is shown. */
export const offeredSetups = (setups: Setup[], chosen: string) => setups.filter(s => s.current || s.id === chosen);
/** The entry timeframe of a new setup timeframe: the same one, or the longest the catalogue allows with it. */
export function entryFor(setup: Setup, zone: ZoneTimeframe, entry: EntryTimeframe): EntryTimeframe {
  const allowed = entriesOf(setup.parameters[0], zone);
  return allowed.includes(entry) ? entry : allowed.at(-1)!;
}
/** The timeframes of the form that another setup can have: only the current versions know days, weeks and months. */
export function pairFor(setup: Setup, {zone_tf_s: zone, observation_tf_s: entry}: Timeframes): Timeframes {
  const zones = zonesOf(setup.parameters[0]), next = zones.includes(zone) ? zone : zones.at(-1)!;
  return {zone_tf_s: next, observation_tf_s: entryFor(setup, next, entry)};
}
const usualText = ({whole, denominator}: ParameterField, pair: Timeframes) =>
  denominator ? `${usualValue(whole, pair)}/${usualValue(denominator, pair)}` : String(usualValue(whole, pair));
/** The value shown in the field, whether or not it goes into the request. */
export const parameterValue = (fields: Pick<HypothesisFields, keyof Timeframes | 'parameters'>, field: ParameterField) =>
  fields.parameters[field.key] ?? usualText(field, fields);

export function fieldsFrom(body: HypothesisBody, setups: Setup[]): HypothesisFields {
  const id = body.setup ?? FIRST_SETUP, setup = setups.find(s => s.id === id), parameters: Record<string, string> = {};
  for (const field of setup ? parameterFields(setup) : []) {
    const halves = [field.whole, field.denominator].filter(p => p !== null), sent = halves.map(p => body.parameters[p.name]);
    if (sent.every(value => value === undefined)) continue;
    const text = halves.map((p, i) => sent[i] ?? usualValue(p, body)).join('/');
    if (halves.some(byTimeframe) || text !== usualText(field, body)) parameters[field.key] = text;
  }
  // Years need no dates of their own: the form offers its usual period when the user asks for one.
  const period = body.years ? {by: 'years', years: body.years, start: '', end: ''} as const :
    {by: 'period', years: null, start: fxInput(BigInt(body.start_us)), end: fxInput(BigInt(body.end_us))} as const;
  return {setup: id, ...period, direction: body.direction, zone_tf_s: body.zone_tf_s, observation_tf_s: body.observation_tf_s, parameters,
    layers: layerFields(body.context)};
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
  return period.end <= limit ? [] : [{field: 'end', title: 'Період довший за рік', text: 'Гіпотеза рахується щонайбільше за один рік.',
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

/** What differs from the usual values of this pair of timeframes, named by the catalogue; null when nothing does. */
export function changedParameters(setup: Setup, pair: Timeframes, values: Record<string, number | null>): string | null {
  const changed = parameterFields(setup).flatMap(({label, whole, denominator}) => {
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
    setup.parameters.every(p => values[p.name] === spec.parameters[p.name]) && sameLayers(body.context, request.context) &&
    (['direction', 'zone_tf_s', 'observation_tf_s', 'series_family', 'series_id'] as const).every(name => body[name] === request[name]);
}
/** Null while any field is wrong: an invalid form is never a request. */
export function hypothesisRequest(fields: HypothesisFields, setup: Setup, source: FxSeries, period: FxPeriod, years?: number[], conditions: Condition[] = []): HypothesisBody | null {
  const parameters = parameterNumbers(fields, setup), layers = requestLayers(fields.layers, conditions);
  if (!parameters || !layers) return null;
  // The server chooses a value that depends on the timeframe until the user does.
  for (const {key, whole, denominator} of parameterFields(setup)) {
    if (fields.parameters[key] === undefined) for (const p of [whole, denominator]) if (p && byTimeframe(p)) delete parameters[p.name];
  }
  const {series_family, series_id, revision_id, manifest_sha256} = source;
  return hypothesisBody({
    series_family, series_id, revision_id, manifest_sha256, start_us: String(period.start), end_us: String(period.end),
    direction: fields.direction, zone_tf_s: fields.zone_tf_s, observation_tf_s: fields.observation_tf_s, parameters,
    // The first setup stays unnamed, as in every request saved before there was a choice.
    ...(setup.id === FIRST_SETUP ? {} : {setup: setup.id}), ...(years ? {years} : {}), ...(layers.length ? {context: layers} : {}),
  });
}
