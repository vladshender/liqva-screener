import { contiguous, covers, seriesBounds, TICKS, type FxPeriod, type FxSeries } from '../../api/fxSeries';
import { defaultReturnBars, limits, yearEnd, type Direction, type HypothesisBody, type ZoneTimeframe } from '../../api/hypotheses';
import { fxDate, fxInput } from './fxPresentation';
import { readableUtc } from './presentation';
import { DAY_US, periodOrder } from './studyChecks';

const HOUR_US = 3_600_000_000n;
const floor = (value: bigint, step: bigint) => value / step * step;
const ceil = (value: bigint, step: bigint) => floor(value + step - 1n, step);

/** Text as typed; `returnBars` is null until the user changes it, so the server keeps choosing it. */
export type HypothesisParameters = {
  returnBars: string | null; rejectionBars: string; targetBars: string; swingLeft: string; swingRight: string; wick: string;
};
export type HypothesisFields = HypothesisParameters & {start: string; end: string; direction: Direction; zone: ZoneTimeframe};
export const typicalParameters: HypothesisParameters = {
  returnBars: null, rejectionBars: '12', targetBars: '96', swingLeft: '2', swingRight: '2', wick: '1/2',
};
export const emptyFields: HypothesisFields = {...typicalParameters, start: '', end: '', direction: 'long', zone: 300};

export function fieldsFrom(body: HypothesisBody): HypothesisFields {
  const p = body.parameters;
  return {
    start: fxInput(BigInt(body.start_us)), end: fxInput(BigInt(body.end_us)), direction: body.direction, zone: body.zone_tf_s,
    returnBars: p.return_bars === undefined ? null : String(p.return_bars), rejectionBars: String(p.rejection_bars),
    targetBars: String(p.target_bars), swingLeft: String(p.swing_left), swingRight: String(p.swing_right),
    wick: `${p.wick_numerator}/${p.wick_denominator}`,
  };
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
    text: zone === 3600 ? 'Для зони 1 год вкажіть цілу годину, наприклад 10:00.' : 'Час має ділитися на 5 хв, наприклад 10:05.'}));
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

const integerIn = (value: string, [min, max]: readonly [number, number]) => {
  const text = value.trim(), number = Number(text);
  return /^\d{1,4}$/.test(text) && number >= min && number <= max ? number : null;
};
const fraction = (value: string) => {
  const [numerator, denominator, extra] = value.split('/');
  const n = integerIn(numerator, limits.numerator), d = integerIn(denominator ?? '', limits.denominator);
  return n !== null && d !== null && extra === undefined && n <= d ? {n, d} : null;
};
export type ParameterField = keyof HypothesisParameters;
export function parameterProblem(field: ParameterField, value: string): string | null {
  if (field === 'wick') return fraction(value) ? null : 'Введіть частку від 0/1 до 1/1, наприклад 1/2.';
  const swing = field === 'swingLeft' || field === 'swingRight';
  return integerIn(value, swing ? limits.swing : limits.window) !== null ? null :
    `Введіть ціле число від 1 до ${swing ? '32' : '2 880'}.`;
}
/** Names used where a problem is reported away from its field, in the order of the form. */
export const fieldNames = {
  start: 'Від', end: 'До', returnBars: 'Чекати повернення', rejectionBars: 'Чекати відбиття', targetBars: 'Чекати цілі',
  swingLeft: 'Swing: свічок до', swingRight: 'Swing: свічок після', wick: 'Тінь',
} as const satisfies Record<'start' | 'end' | ParameterField, string>;
export type FormField = keyof typeof fieldNames;
export const quoted = (wrong: FormField[]) => wrong.map(field => `«${fieldNames[field]}»`).join(', ');
/** The value shown in the field, whether or not it goes into the request. */
export const parameterValue = (fields: HypothesisFields, field: ParameterField) =>
  field === 'returnBars' ? fields.returnBars ?? String(defaultReturnBars(fields.zone)) : fields[field];

/** Null while any field is wrong: an invalid form is never a request. */
export function hypothesisRequest(fields: HypothesisFields, source: FxSeries, period: FxPeriod): HypothesisBody | null {
  const wick = fraction(fields.wick);
  const windows = (value: string) => integerIn(value, limits.window), swings = (value: string) => integerIn(value, limits.swing);
  const returnBars = fields.returnBars === null ? undefined : windows(fields.returnBars);
  const rejection_bars = windows(fields.rejectionBars), target_bars = windows(fields.targetBars);
  const swing_left = swings(fields.swingLeft), swing_right = swings(fields.swingRight);
  if (!wick || returnBars === null || rejection_bars === null || target_bars === null || swing_left === null || swing_right === null) return null;
  const {series_family, series_id, revision_id, manifest_sha256} = source;
  return {
    series_family, series_id, revision_id, manifest_sha256, start_us: String(period.start), end_us: String(period.end),
    direction: fields.direction, zone_tf_s: fields.zone, observation_tf_s: 300,
    parameters: {...(returnBars === undefined ? {} : {return_bars: returnBars}), rejection_bars, target_bars, swing_left, swing_right,
      wick_numerator: wick.n, wick_denominator: wick.d},
  };
}
