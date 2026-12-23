import { contiguous, covers, seriesBounds, TICKS, type FxPeriod, type FxSeries } from '../../api/fxSeries';
import { byTimeframe, denominatorOf, FIRST_SETUP, hypothesisBody, yearEnd, type Direction, type HypothesisBody, type Setup, type SetupParameter,
  type ZoneTimeframe } from '../../api/hypotheses';
import { fxDate, fxInput } from './fxPresentation';
import { count, readableUtc } from './presentation';
import { DAY_US, periodOrder } from './studyChecks';

const HOUR_US = 3_600_000_000n;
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

/** `parameters` holds text as typed, and only for the fields the user has changed. */
export type HypothesisFields = {
  setup: string; start: string; end: string; direction: Direction; zone: ZoneTimeframe; parameters: Record<string, string>;
};
export const emptyFields: HypothesisFields = {setup: FIRST_SETUP, start: '', end: '', direction: 'long', zone: 300, parameters: {}};
const usualText = ({whole, denominator}: ParameterField, zone: ZoneTimeframe) =>
  denominator ? `${whole.default[zone]}/${denominator.default[zone]}` : String(whole.default[zone]);
/** The value shown in the field, whether or not it goes into the request. */
export const parameterValue = (fields: Pick<HypothesisFields, 'zone' | 'parameters'>, field: ParameterField) =>
  fields.parameters[field.key] ?? usualText(field, fields.zone);

export function fieldsFrom(body: HypothesisBody, setups: Setup[]): HypothesisFields {
  const id = body.setup ?? FIRST_SETUP, setup = setups.find(s => s.id === id), zone = body.zone_tf_s, parameters: Record<string, string> = {};
  for (const field of setup ? parameterFields(setup) : []) {
    const halves = [field.whole, field.denominator].filter(p => p !== null), sent = halves.map(p => body.parameters[p.name]);
    if (sent.every(value => value === undefined)) continue;
    const text = halves.map((p, i) => sent[i] ?? p.default[zone]).join('/');
    if (halves.some(byTimeframe) || text !== usualText(field, zone)) parameters[field.key] = text;
  }
  return {setup: id, start: fxInput(BigInt(body.start_us)), end: fxInput(BigInt(body.end_us)), direction: body.direction, zone, parameters};
}

function lastYear(series: FxSeries): FxPeriod | null {
  const bounds = seriesBounds(series), end = floor(bounds.end, DAY_US), first = ceil(bounds.start, DAY_US);
  if (end - first < DAY_US) return null;
  let start = end - 366n * DAY_US;
  if (start < first) start = first;
  while (yearEnd(start) < end) start += DAY_US;
  return {start, end};
}
/** The last available year: the longest period of a single series, then the latest one. Bounds are never merged. */
export function defaultHypothesisPeriod(series: FxSeries[]): FxPeriod | null {
  const days = ({start, end}: FxPeriod) => Math.min(365, Number((end - start) / DAY_US));
  let best: FxPeriod | null = null;
  for (const item of series) {
    const next = lastYear(item);
    if (next && (!best || days(next) > days(best) || days(next) === days(best) && next.end > best.end)) best = next;
  }
  if (best || !series.length) return best;
  // Less than a full day of data: offer whole hours, which fit both zone timeframes.
  const {start, end} = seriesBounds(series[0]);
  const hours = {start: ceil(start, HOUR_US), end: floor(end, HOUR_US)};
  return hours.start < hours.end ? hours : null;
}

/** Ticks that cover the period but were loaded with gaps: never chosen automatically, only offered. */
export const ticksWithGaps = (options: FxSeries[], period: FxPeriod) =>
  options.find(s => s.series_family === TICKS && covers(s, period) && !contiguous(s)) ?? null;

export type HypothesisPeriodProblem = {
  field: 'start' | 'end'; title: string | null; text: string; fix?: {label: string; start?: bigint; end?: bigint};
};
export function hypothesisPeriodProblems(period: FxPeriod, zone: ZoneTimeframe, bounds: FxPeriod, symbol: string): HypothesisPeriodProblem[] {
  const order = periodOrder(period);
  if (order) return [{field: 'end', title: order.title, text: order.text}];
  const step = BigInt(zone) * 1_000_000n;
  const uneven = (['start', 'end'] as const).filter(field => period[field] % step).map(field => ({field, title: null,
    text: zone === 3600 ? 'Для таймфрейму 1 год вкажіть цілу годину, наприклад 10:00.' : 'Час має ділитися на 5 хв, наприклад 10:05.'}));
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

const integerIn = (value: string, {minimum, maximum}: SetupParameter) => {
  const text = value.trim(), number = Number(text);
  return /^\d{1,10}$/.test(text) && number >= minimum && number <= maximum ? number : null;
};
/** The request values behind one field; null while the text is wrong. */
function parsed({whole, denominator}: ParameterField, value: string): Record<string, number> | null {
  if (!denominator) {
    const number = integerIn(value, whole);
    return number === null ? null : {[whole.name]: number};
  }
  const [above, below, extra] = value.split('/'), n = integerIn(above, whole), d = integerIn(below ?? '', denominator);
  return n !== null && d !== null && extra === undefined && n <= d ? {[whole.name]: n, [denominator.name]: d} : null;
}
export const parameterProblem = (field: ParameterField, value: string): string | null => parsed(field, value) ? null : field.denominator
  ? 'Введіть частку від 0/1 до 1/1, наприклад 1/2.' : `Введіть ціле число від ${count(field.whole.minimum)} до ${count(field.whole.maximum)}.`;
export const quoted = (labels: string[]) => labels.map(label => `«${label}»`).join(', ');

/** What differs from the usual values of this timeframe, named by the catalogue; null when nothing does. */
export function changedParameters(setup: Setup, zone: ZoneTimeframe, values: Record<string, number | null>): string | null {
  const changed = parameterFields(setup).flatMap(({label, whole, denominator}) => {
    const value = values[whole.name] ?? whole.default[zone];
    if (!denominator) return value === whole.default[zone] ? [] : [`${label} ${count(value)}`];
    const below = values[denominator.name] ?? denominator.default[zone];
    return value * denominator.default[zone] === below * whole.default[zone] ? [] : [`${label} ${value}/${below}`];
  });
  return changed.length ? changed.join(' · ') : null;
}
/** Every parameter of the form as numbers; null while any of them is wrong. */
export function parameterNumbers(fields: HypothesisFields, setup: Setup): Record<string, number> | null {
  const all: Record<string, number> = {};
  for (const field of parameterFields(setup)) {
    const values = parsed(field, parameterValue(fields, field));
    if (!values) return null;
    Object.assign(all, values);
  }
  return all;
}
/** Null while any field is wrong: an invalid form is never a request. */
export function hypothesisRequest(fields: HypothesisFields, setup: Setup, source: FxSeries, period: FxPeriod): HypothesisBody | null {
  const parameters = parameterNumbers(fields, setup);
  if (!parameters) return null;
  // The server chooses a value that depends on the timeframe until the user does.
  for (const {key, whole, denominator} of parameterFields(setup)) {
    if (fields.parameters[key] === undefined) for (const p of [whole, denominator]) if (p && byTimeframe(p)) delete parameters[p.name];
  }
  const {series_family, series_id, revision_id, manifest_sha256} = source;
  return hypothesisBody({
    series_family, series_id, revision_id, manifest_sha256, start_us: String(period.start), end_us: String(period.end),
    direction: fields.direction, zone_tf_s: fields.zone, observation_tf_s: 300, parameters,
    // The first setup stays unnamed, as in every request saved before there was a choice.
    ...(setup.id === FIRST_SETUP ? {} : {setup: setup.id}),
  });
}
