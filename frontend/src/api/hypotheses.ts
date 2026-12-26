import { ApiError, integer, object, request, text } from './client';
import { fxFamily, fxSeriesRef, parseFxProfile } from './fxSeries';
import { chosenPlan, everyField, parsePlans, parseTradeDivision, parseTrades, parseTradesOverview, parseUses, savedPlan, tradeSums, type Plan, type Trades } from './hypothesisTrades';
import { array, hash, one, pattern, shape, uuid } from './native';
import { between, count, fail, nullable, pointUnits, share, tally, unique, type Parser } from './wire';

export { pointUnits };
const choice = <const T extends number>(...values: T[]) => (v: unknown): T => values.includes(v as T) ? v as T : fail();
const time = (v: unknown) => {
  const s = integer(v);
  return BigInt(s) <= 4102444800000000n ? s : fail();
};

export function unwrap(value: unknown): unknown {
  return shape({data: (v: unknown) => v, meta: shape({request_id: uuid, truncated: one(false)})})(value).data;
}

const DAY_US = 86_400_000_000n;
/** The latest end the server accepts: one calendar year of the UTC start date, 29 February → 28 February. */
export function yearEnd(start: bigint): bigint {
  const date = new Date(Number(start / DAY_US) * 86_400_000);
  const month = date.getUTCMonth(), day = date.getUTCDate();
  const next = Date.UTC(date.getUTCFullYear() + 1, month, month === 1 && day === 29 ? 28 : day);
  return start + BigInt((next - date.getTime()) / 86_400_000) * DAY_US;
}

// ---- a run on several years: one period for each of them
export const MAX_YEARS = 30;
const calendarYear = between(1970, 2099);
/** A calendar year ends at 22:00 UTC, when the market closes for the New Year; a yearly MT5 file ends there too. */
export function yearRange(year: number): {start: bigint; end: bigint} {
  const start = (y: number) => BigInt(Date.UTC(y, 0, 1)) * 1000n;
  return {start: start(year), end: start(year + 1) - 7_200_000_000n};
}
const growing = (years: number[]) => years.every((year, i) => i === 0 || year > years[i - 1]);
/** The years of a request or a history row; null for one period. Their edges are those of the first and the last year. */
function yearsOf(value: unknown, {start_us, end_us}: {start_us: string; end_us: string}): number[] | null {
  if (value === undefined) return null;
  const years = array(calendarYear, MAX_YEARS)(value);
  return years.length && growing(years) && start_us === String(yearRange(years[0]).start) && end_us === String(yearRange(years.at(-1)!).end) ? years : fail();
}

// ---- the year kept for the final check; the server names the same version and refuses everything else
const HOLDOUT = 'fx-holdout-2026-v1';
/** An ordinary run ends here at the latest. */
export const RESERVED_START = 1_767_225_600_000_000n;
const FINAL = {start_us: String(RESERVED_START), end_us: '1798754400000000'};
/** A final check covers exactly the reserved year; an ordinary request has no `final_of`. */
function finalOrigin(value: unknown, {start_us, end_us}: {start_us: string; end_us: string}): string | null {
  if (value === undefined) return null;
  return start_us === FINAL.start_us && end_us === FINAL.end_us ? uuid(value) : fail();
}

export const direction = one('long', 'short');
/** Candles the setup is found on, and candles of the entry and everything after it; the second are never longer. */
const zoneTimeframe = choice(60, 300, 900, 3600, 14400, 28800, 86400, 604800, 2592000), entryTimeframe = choice(60, 300, 900, 3600);
export type Direction = ReturnType<typeof direction>;
export type ZoneTimeframe = ReturnType<typeof zoneTimeframe>;
export type EntryTimeframe = ReturnType<typeof entryTimeframe>;
export type Timeframes = {zone_tf_s: ZoneTimeframe; observation_tf_s: EntryTimeframe};
/** Days, weeks and months follow the calendar: the number of a month is only its name, never a length of time. */
export const byCalendar = (zone: ZoneTimeframe) => zone >= 86400;

// ---- what the server can run: names, steps and parameters of every setup come from here
/** Requests, results and history rows without a `setup` belong to this one, whatever version is current. */
export const FIRST_SETUP = 'fvg-retest-rejection-swing-v1';
const setupId = pattern(/^[a-z][a-z0-9-]{0,63}-v[1-9][0-9]{0,3}$/), key = pattern(/^[a-z][a-z0-9_]{0,63}$/);
const label = (v: unknown) => { const s = text(v); return s.trim() ? s : fail(); };
const whole = between(0, 1_000_000_000);
/** A record whose keys are timeframes. Integer keys are always listed from the smallest. */
const byKey = <K extends number, T>(tf: Parser<K>, parse: Parser<T>) => (v: unknown) =>
  Object.fromEntries(Object.entries(object(v)).map(([name, item]) => [tf(Number(name)), parse(item)])) as Partial<Record<K, T>>;
/** The usual value of every pair the server accepts: setup timeframe, then entry timeframe. */
const parameterFields = shape({
  name: key, label, note: label, unit: one('entry', 'setup'), type: one('integer'), minimum: whole, maximum: whole, default: byKey(zoneTimeframe, byKey(entryTimeframe, whole)),
  maximum_by_setup: byKey(zoneTimeframe, whole),
});
/** Some setup timeframes have a smaller limit of their own. */
const parseParameter = (value: unknown) => parameterFields({maximum_by_setup: {}, ...object(value)});
export type SetupParameter = ReturnType<typeof parseParameter>;
const setupFields = shape({
  id: setupId, name: label, description: label, current: one(true, false), steps: array(shape({state: key, name: label, note: label}), 20), parameters: array(parseParameter, 50),
  plans: array(text, 200), formation: nullable(shape({name: label, description: label, entry_long: label, entry_short: label, stop: label})), level_hours: nullable((v: unknown) => levelHours(v)), uses: parseUses,
});
// ---- hours of a day whose high or low is the level of a setup
export const levelCities = ['london', 'new_york', 'tokyo'] as const;
export type LevelCity = typeof levelCities[number];
const clock = pattern(/^([01][0-9]|2[0-3]):[0-5][0-9]$/), parseLevelHours = shape({city: one(...levelCities), start: clock, end: clock});
export type LevelHours = ReturnType<typeof parseLevelHours>;
export const levelHours = (value: unknown): LevelHours => { const hours = parseLevelHours(value); return hours.start === hours.end ? fail() : hours; };
/** The minute of the day that a clock shows. */
export const minuteOf = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3));
/** A setup that takes its level from hours has them in every request and every result; any other never does. */
const levelOf = (value: unknown, setup: Setup): {level_hours?: LevelHours} =>
  (value !== undefined) !== (setup.level_hours !== null) ? fail() : value === undefined ? {} : {level_hours: levelHours(value)};

/** A setup with the plans it offers. `known` has every plan of the catalogue: a saved run may have one that is offered no more. */
const parseSetup = (known: Plan[]) => (value: unknown) => {
  const setup = setupFields({plans: [], formation: null, level_hours: null, uses: everyField, ...object(value)});
  if (!unique(setup.plans)) fail();
  return {...setup, plans: setup.plans.map(id => known.find(p => p.id === id) ?? fail()), known};
};
export type Setup = ReturnType<ReturnType<typeof parseSetup>>;
const lastSteps = ['confirmed', 'tracking', 'reached'];
/** What a layer of context asks of a larger timeframe: its short name follows the timeframe, «4 год: у зоні FVG». */
const layerTimeframe = choice(300, 900, 3600, 14400, 28800, 86400, 604800, 2592000);
export type LayerTimeframe = ReturnType<typeof layerTimeframe>;
const parseCondition = shape({id: key, name: label, short: label, description: label,
  bars: shape({label, note: label, minimum: whole, maximum: byKey(layerTimeframe, whole), default: byKey(layerTimeframe, whole)})});
export type Condition = ReturnType<typeof parseCondition>;
export const layerTimeframes = ({bars}: Condition) => Object.keys(bars.default).map(Number) as LayerTimeframe[];
export type Catalogue = {setups: Setup[]; conditions: Condition[]};
export function parseCatalogue(value: unknown): Catalogue {
  const {setups: rows, conditions: asked = [], plans = []} = object(unwrap(value)), conditions = array(parseCondition, 200)(asked);
  if (!unique(conditions.map(c => c.id)) || conditions.some(({bars}) => !Object.keys(bars.default).length || Object.keys(bars.default).join() !== Object.keys(bars.maximum).join() ||
    Object.entries(bars.default).some(([tf, usual]) => usual < bars.minimum || usual > bars.maximum[Number(tf) as LayerTimeframe]!))) fail();
  return {setups: checkSetups(array(parseSetup(parsePlans(plans)), 200)(rows)), conditions};
}
export const parseSetups = (value: unknown): Setup[] => parseCatalogue(value).setups;
function checkSetups(setups: Setup[]): Setup[] {
  if (!setups.some(s => s.current) || !unique(setups.map(s => s.id))) fail();
  for (const {steps, parameters} of setups) {
    const states = steps.map(s => s.state);
    if (states.length < 4 || states.slice(-3).join() !== lastSteps.join() || !unique([...states.slice(0, -1), ...outcomes, 'merged']) ||
      !unique(parameters.map(p => p.name))) fail();
    const pairs = parameters.map(p => zonesOf(p).flatMap(zone => entriesOf(p, zone).map(entry => `${zone}:${entry}`)).join());
    if (!pairs.length || new Set(pairs).size > 1 || parameters.some(p => zonesOf(p).some(zone => !entriesOf(p, zone).length ||
      Object.values(p.default[zone]!).some(v => v < p.minimum || v > maximumOf(p, zone))) ||
      Object.entries(p.maximum_by_setup).some(([zone, most]) => !(zone in p.default) || most > p.maximum))) fail();
    for (const p of parameters) firstPairs.forEach(pair => usualValue(p, pair));
  }
  return setups;
}
/** A setup that waits in its own candles, or for the price to come to a level of some hours, waits through closures and gaps, and its results say how. */
export const longLife = (setup: Setup) => setup.level_hours !== null || setup.parameters.some(p => p.unit === 'setup');
/** The steps a candidate waits in before its entry. */
const phasesOf = (setup: Setup) => setup.steps.slice(0, -3).map(s => s.state);
/** What the catalogue allows: every parameter of a setup has the same pairs. */
export const zonesOf = (p: SetupParameter) => Object.keys(p.default).map(Number) as ZoneTimeframe[];
export const entriesOf = (p: SetupParameter, zone: ZoneTimeframe) => Object.keys(p.default[zone] ?? {}).map(Number) as EntryTimeframe[];
export const maximumOf = (p: SetupParameter, zone: ZoneTimeframe) => p.maximum_by_setup[zone] ?? p.maximum;
const hasPair = (setup: Setup, {zone_tf_s, observation_tf_s}: Timeframes) => entriesOf(setup.parameters[0], zone_tf_s).includes(observation_tf_s);
export const usualValue = (p: SetupParameter, {zone_tf_s, observation_tf_s}: Timeframes): number => p.default[zone_tf_s]?.[observation_tf_s] ?? fail();
/** The pairs there were first. A value that differs between them is saved as null, for every pair, when the server chose it. */
const firstPairs = [{zone_tf_s: 300, observation_tf_s: 300}, {zone_tf_s: 3600, observation_tf_s: 300}] as const;
/** The server picks such a value itself, so it is sent only when the user has changed it. */
export const byTimeframe = (p: SetupParameter) => usualValue(p, firstPairs[0]) !== usualValue(p, firstPairs[1]);
/** `X_numerator` and `X_denominator` are the two halves of one share. */
export const denominatorOf = (setup: Setup, {name}: SetupParameter) => !name.endsWith('_numerator') ? undefined :
  setup.parameters.find(p => p.name === name.replace(/_numerator$/, '_denominator'));

type Saved = Record<string, number | null>;
/** Every parameter of the setup within its limits; null stands for a usual value that depends on the timeframe. */
function savedRules(setup: Setup, zone: ZoneTimeframe): Parser<Saved> {
  const fields = shape(Object.fromEntries(setup.parameters.map(p => {
    const value = between(p.minimum, maximumOf(p, zone));
    return [p.name, byTimeframe(p) ? nullable(value) : value];
  })) as Record<string, Parser<number | null>>);
  return v => {
    const rules = fields(v);
    for (const p of setup.parameters) {
      const denominator = denominatorOf(setup, p);
      if (denominator && rules[p.name]! > rules[denominator.name]!) fail();
    }
    return rules;
  };
}

// ---- layers of context: what every entry is asked about larger timeframes
const parseLayer = shape({timeframe_s: layerTimeframe, condition: key, bars: between(1, 500)});
export type Layer = ReturnType<typeof parseLayer>;
export const MAX_LAYERS = 2;
/** From the largest, and the last one is still larger than the setup; a request without layers has no such field. */
function layersOf(value: unknown, zone: ZoneTimeframe): Layer[] | null {
  if (value === undefined) return null;
  const layers = array(parseLayer, MAX_LAYERS)(value);
  return layers.length && layers.every(({timeframe_s}, i) => timeframe_s > (layers[i + 1]?.timeframe_s ?? zone)) ? layers : fail();
}
/** The layers an entry needed, as a comparison of two runs names them. */
export const requiredLayers = (value: unknown): Layer[] => { const layers = array(parseLayer, MAX_LAYERS)(value); return layers.length ? layers : fail(); };

// ---- what else an entry needs to become a trade
export const cities = ['london', 'new_york'] as const;
export type City = typeof cities[number];
const parseHours = shape({city: one(...cities), start: clock, end: clock});
export type EntryHours = ReturnType<typeof parseHours>;
export const entryHours = (value: unknown): EntryHours => { const hours = parseHours(value); return hours.start === hours.end ? fail() : hours; };
/** `context_required: true` stands for entries only where every layer agrees; without it the layers divide the entries. */
export type EntryRules = {hours?: EntryHours; context_required?: true};
/** Both decide which entries are traded, so both need a plan; a run without them has no such fields. */
function entryRules(hours: unknown, required: unknown, layers: Layer[] | null, planned: boolean): EntryRules {
  if ((hours !== undefined || required !== undefined) && !planned || required !== undefined && !layers) fail();
  return {...(hours === undefined ? {} : {hours: entryHours(hours)}), ...(required === undefined ? {} : {context_required: one(true)(required)})};
}

const sourceFields = {series_family: fxFamily, ...fxSeriesRef};
const requestFields = {
  ...sourceFields, start_us: time, end_us: time, direction, zone_tf_s: zoneTimeframe, observation_tf_s: entryTimeframe,
};
/** Both ends of a period are on this step: whole hours from the setup of one hour, entry candles below it. */
export const periodStep = ({zone_tf_s, observation_tf_s}: Timeframes) => BigInt(zone_tf_s >= 3600 ? 3600 : observation_tf_s) * 1_000_000n;
type RequestFields = {start_us: string; end_us: string} & Timeframes;
function checkRequest<T extends RequestFields>(body: T, chosen: unknown): T & {years?: number[]} {
  const years = yearsOf(chosen, body);
  if (body.observation_tf_s > body.zone_tf_s) fail();
  if (years) return {...body, years};
  const start = BigInt(body.start_us), end = BigInt(body.end_us), step = periodStep(body);
  if (start >= end || end > yearEnd(start) || start % step || end % step) fail();
  return body;
}
const plainInteger = between(-Number.MAX_SAFE_INTEGER, Number.MAX_SAFE_INTEGER);
/**
 * The structure of a request only: it may be read from the tab before the catalogue is. The form and the server check the limits.
 * Keys are written in one order, so equal requests are equal strings.
 */
export function hypothesisBody(value: unknown) {
  const {setup, final_of, years, context, plan, hours, context_required, level_hours, ...rest} = object(value);
  const {years: chosen, ...body} = checkRequest(shape({...requestFields, parameters: (v: unknown): Record<string, number> => Object.fromEntries(
    Object.entries(object(v)).sort(([a], [b]) => a < b ? -1 : 1).map(([name, item]) => [key(name), plainInteger(item)]))})(rest), years);
  const origin = finalOrigin(final_of, body);
  if (origin !== null && chosen) fail();
  const layers = layersOf(context, body.zone_tf_s);
  return {...body, ...(setup === undefined ? {} : {setup: setupId(setup)}), ...(origin === null ? {} : {final_of: origin}), ...(chosen ? {years: chosen} : {}),
    ...(layers ? {context: layers} : {}), ...(plan === undefined ? {} : {plan: chosenPlan(plan)}), ...entryRules(hours, context_required, layers, plan !== undefined),
    ...(level_hours === undefined ? {} : {level_hours: levelHours(level_hours)})};
}
export type HypothesisBody = ReturnType<typeof hypothesisBody>;

// ---- input evidence of the saved result
const datasetFields = {
  instrument_id: pattern(/^i2_[0-9a-f]{64}$/), ...fxSeriesRef, identity_json: text, provenance_json: one('{}'), pin_id: one(null),
};
const gridFields = {
  timeframe_s: zoneTimeframe, session_bars: count, usable_bars: count,
  profile: one('fx-study-bar-admission-v1'), release_policy: one('fx-monotone-bar-release-v1'),
  calendar: one('fx-market-calendar-v1'), gap_rule: one('fx-gap-rule-v1'),
};
const firstGrid = shape({...gridFields, warmup_start_us: time});
const longGrid = shape({...gridFields, silent_bars: count, gap_bars: count, not_loaded_bars: count, bar_rule: one('fx-quoted-bars-v1', 'fx-calendar-bars-v1')});
export type HypothesisGrid = Pick<ReturnType<typeof firstGrid>, keyof typeof gridFields>;
type PinnedRequest = Pick<HypothesisBody, keyof typeof sourceFields | keyof Timeframes>;
function parseDataset(value: unknown, body: PinnedRequest) {
  const dataset = shape(datasetFields)(value);
  if (dataset.series_id !== body.series_id || dataset.revision_id !== body.revision_id ||
    dataset.manifest_sha256 !== body.manifest_sha256) fail();
  return {dataset, profile: parseFxProfile(JSON.parse(dataset.identity_json), body.series_family)};
}
function parseGrids(value: unknown, setup: Setup, body: PinnedRequest): HypothesisGrid[] {
  const long = longLife(setup) ? array(longGrid, 2)(value) : null, grids: HypothesisGrid[] = long ?? array(firstGrid, 2)(value);
  if (long?.some(g => (g.bar_rule === 'fx-calendar-bars-v1') !== byCalendar(g.timeframe_s) || g.usable_bars + g.silent_bars + g.gap_bars + g.not_loaded_bars > g.session_bars)) fail();
  // A level from hours needs the entry candles only.
  if (grids.map(g => g.timeframe_s).join() !== [...new Set([body.observation_tf_s, ...(setup.level_hours ? [] : [body.zone_tf_s])])].join()) fail();
  for (const {timeframe_s, session_bars, usable_bars} of grids) {
    // Days, weeks and months need no share of their own: one usable candle is enough to begin.
    if (!usable_bars || usable_bars > session_bars || !byCalendar(timeframe_s) && usable_bars * 100 < 90 * session_bars) fail();
  }
  return grids;
}
const reason = pattern(/^[a-z][a-z0-9_]{0,127}$/);
const message = (v: unknown) => { const s = text(v); return s.trim() && s.length <= 512 ? s : fail(); };

// ---- jobs
const states = ['running', 'cancel_requested', 'succeeded', 'failed', 'cancelled', 'interrupted'] as const;
const stages = ['reading', 'evaluating', 'writing'] as const;
export type HypothesisStage = typeof stages[number];
/** A run on several years first checks the data of every year, then calculates them one by one, then adds them up. */
const yearSteps = ['checking', 'computing', 'combining'] as const;
const parsePlace = shape({step: one(...yearSteps), number: between(1, MAX_YEARS), total: between(1, MAX_YEARS), year: calendarYear});
export type YearPlace = ReturnType<typeof parsePlace>;
const progressFields = shape({stage: one(...stages), timeframe_s: zoneTimeframe, through_us: time});
function parseProgress(value: unknown) {
  const {year, ...rest} = object(value), place = year === undefined ? null : parsePlace(year);
  if (place && place.number > place.total) fail();
  return {...progressFields(rest), year: place};
}
const jobFields = shape({
  job_id: uuid, state: one(...states), stage: one(...states, ...stages), run_id: nullable(uuid),
  created_us: time, updated_us: time, error_code: nullable(reason), message: nullable(message),
  progress: nullable(parseProgress),
});
export function parseHypothesisJob(value: unknown, id?: string) {
  const job = jobFields(unwrap(value));
  const stopped = ['failed', 'cancelled', 'interrupted'].includes(job.state);
  if (id !== undefined && job.job_id !== id || job.run_id !== (job.state === 'succeeded' ? job.job_id : null) ||
    (job.error_code !== null) !== stopped || job.progress !== null && job.state !== 'running' ||
    job.stage !== (job.progress?.stage ?? job.state) || BigInt(job.updated_us) < BigInt(job.created_us)) fail();
  return job;
}
export type HypothesisJob = ReturnType<typeof parseHypothesisJob>;
export const finished = (job: HypothesisJob) => job.state !== 'running' && job.state !== 'cancel_requested';

// ---- saved result
export const outcomes = ['reached', 'invalidated', 'expired', 'no_target', 'market_closed', 'ambiguous', 'unknown', 'censored'] as const;
export type Outcome = typeof outcomes[number] | 'merged';
export type Tally = Partial<Record<Outcome, number>> & Record<typeof outcomes[number], number>;
const quartile = pattern(/^(0|[1-9][0-9]{0,8})(\.[0-9]{1,2})?$/);
/** Exact hundredths of a bar; the wire value is a decimal string and never becomes a float. */
export function hundredths(value: string): bigint {
  const [whole, part = ''] = value.split('.');
  return BigInt(whole) * 100n + BigInt(part.padEnd(2, '0'));
}
/** Who came into a period already waiting, and whom a gap of more than five minutes met before the entry. */
const longFields = {carried_in: count, long_gaps: shape({cases: count, entries: count})};
/** Why some hours of a day gave no level, in the order the report has them. */
export const levelRefusals = ['closed', 'gap', 'not_loaded', 'no_quotes'] as const;
const parseWindows = shape({total: count, levels: count, without: tally(levelRefusals, count)});
export type LevelWindows = ReturnType<typeof parseWindows>;
/** Every window has a level or one reason, and every level began one case that did not come from before. */
function levelWindows(value: unknown, setup: Setup, begun: number): LevelWindows | null {
  if (!setup.level_hours) return value === undefined ? null : fail();
  const windows = parseWindows(value), {total, levels, without} = windows;
  return total === levels + levelRefusals.reduce((sum, why) => sum + without[why], 0) && levels === begun ? windows : fail();
}
export function hypothesisSummary(all: unknown, setup: Setup) {
  const {carried_in, long_gaps, level_windows, ...value} = object(all);
  const long = longLife(setup) ? shape(longFields)({carried_in, long_gaps}) : carried_in === undefined && long_gaps === undefined ? null : fail();
  const terminalOf = object(object(value).terminal);
  // Only a setup that joins entries has this end; the first one never does.
  const ends: Outcome[] = 'merged' in terminalOf && setup.id !== FIRST_SETUP ? [...outcomes, 'merged'] : [...outcomes];
  const active = [...phasesOf(setup), 'tracking'], states = [...active, 'confirmed', ...ends], path = setup.steps.map(s => s.state);
  const s = shape({
    candidates: count, reached_state: tally(states, count), terminal: tally(ends, count) as Parser<Tally>, censored_phase: tally(active, count),
    reached_share: tally(states, share), terminal_share: tally(ends, share),
    bars_to_target: shape({observations: count, p25: nullable(quartile), median: nullable(quartile), p75: nullable(quartile)}),
    interpretation: text,
  })(value);
  const {candidates, reached_state, terminal, bars_to_target: bars} = s;
  if (ends.reduce((sum, end) => sum + terminal[end]!, 0) !== candidates || reached_state[path[0]] !== candidates) fail();
  if (path.some((step, i) => i > 0 && reached_state[step] > reached_state[path[i - 1]])) fail();
  if (ends.some(end => reached_state[end] !== terminal[end]) || terminal.reached !== bars.observations) fail();
  if (active.reduce((sum, phase) => sum + s.censored_phase[phase], 0) !== terminal.censored) fail();
  for (const [counts, shares] of [[reached_state, s.reached_share], [terminal, s.terminal_share]] as const) {
    for (const [state, part] of Object.entries(shares)) {
      if (part.denominator !== candidates || part.numerator !== (counts as Record<string, number>)[state]) fail();
    }
  }
  const {p25, median, p75} = bars;
  if (bars.observations === 0) {
    if (p25 !== null || median !== null || p75 !== null) fail();
  } else {
    if (p25 === null || median === null || p75 === null) return fail();
    const [low, middle, high] = [p25, median, p75].map(hundredths);
    if (low <= 0n || low > middle || middle > high) fail();
  }
  if (long && (long.carried_in > candidates || long.long_gaps.cases > candidates || long.long_gaps.entries > Math.min(long.long_gaps.cases, reached_state.tracking))) fail();
  return {...s, long, windows: levelWindows(level_windows, setup, candidates - (long?.carried_in ?? 0))};
}
export type HypothesisSummary = ReturnType<typeof hypothesisSummary>;

// ---- entries against random candles; runs saved before it was introduced do not have it
export const entryStates = ['reached', 'invalidated', 'ambiguous', 'expired', 'market_closed', 'unknown', 'censored'] as const;
const entryGroup = shape({terminal: tally(entryStates, count), reached_share: share});
const points = pattern(/^-?(0|[1-9][0-9]{0,2})\.[0-9]{12}$/), positive = pattern(/^(0|[1-9][0-9]{0,8})\.[0-9]{1,9}$/);
/** How many random candles an entry has under each profile; runs saved under the first one keep their numbers. */
const randomPerEntry = {
  'same-hour-20-paired-day-bootstrap-2000-p2.5-p97.5-min30-v1': 20,
  'same-hour-100-paired-day-bootstrap-2000-p2.5-p97.5-min30-v2': 100,
} as const;
const comparisonFields = shape({
  profile: one(...Object.keys(randomPerEntry) as (keyof typeof randomPerEntry)[]), entries: count, compared: count, random_per_entry: choice(20, 100),
  excluded: shape({no_stop_distance: count, few_random_candles: count}), setup: entryGroup, random: entryGroup,
  difference_pp: nullable(points), difference_ci_low_pp: nullable(points), difference_ci_high_pp: nullable(points),
  difference_ci_reason: nullable(one('insufficient_days')), days: count,
  median_target_distance: nullable(positive), median_stop_distance: nullable(positive), median_target_to_stop: nullable(positive), limits: text,
});
type Difference = {compared: number; difference_pp: string | null; difference_ci_low_pp: string | null; difference_ci_high_pp: string | null};
function checkDifference({compared, difference_pp, difference_ci_low_pp: low, difference_ci_high_pp: high}: Difference) {
  if ((difference_pp === null) !== (compared === 0) || (low === null) !== (high === null) || low !== null && compared === 0 ||
    low !== null && high !== null && pointUnits(low) > pointUnits(high)) fail();
}
export function hypothesisComparison(value: unknown) {
  const c = comparisonFields(value), {compared, difference_ci_low_pp: low} = c;
  if (c.random_per_entry !== randomPerEntry[c.profile]) fail();
  if (c.entries !== compared + c.excluded.no_stop_distance + c.excluded.few_random_candles || c.days > compared) fail();
  for (const [group, size] of [[c.setup, compared], [c.random, compared * c.random_per_entry]] as const) {
    if (entryStates.reduce((sum, key) => sum + group.terminal[key], 0) !== size || group.reached_share.denominator !== size ||
      group.reached_share.numerator !== group.terminal.reached) fail();
  }
  checkDifference(c);
  if ([c.median_target_distance, c.median_stop_distance, c.median_target_to_stop].some(v => (v === null) !== (compared === 0))) fail();
  if ((low === null) !== (c.difference_ci_reason !== null)) fail();
  return c;
}
export type HypothesisComparison = ReturnType<typeof hypothesisComparison>;

// ---- the same comparison for the entries divided by what a larger timeframe was
export const contextStates = ['match', 'other', 'unknown'] as const;
const division = shape({
  groups: tally(contextStates, hypothesisComparison),
  match_minus_other: shape({difference_pp: nullable(points), difference_ci_low_pp: nullable(points), difference_ci_high_pp: nullable(points),
    difference_ci_reason: nullable(one('insufficient_days', 'resample_missing_cohort'))}),
});
export type Division = ReturnType<typeof division>;
/** Every entry is in one group of each division, so the groups always add up to the whole. */
function parseDivision(value: unknown, whole: HypothesisComparison): Division {
  const part = division(value), {match, other} = part.groups, {difference_ci_reason: why, ...between} = part.match_minus_other;
  checkDifference({compared: Math.min(match.compared, other.compared), ...between});
  if ((between.difference_ci_low_pp === null) !== (why !== null)) fail();
  const groups = contextStates.map(state => part.groups[state]);
  const parts: ((c: HypothesisComparison) => number)[] = [c => c.entries, c => c.compared, c => c.excluded.no_stop_distance,
    ...entryStates.flatMap(state => [(c: HypothesisComparison) => c.setup.terminal[state], (c: HypothesisComparison) => c.random.terminal[state]])];
  if (groups.some(group => group.profile !== whole.profile) || parts.some(of => groups.reduce((sum, group) => sum + of(group), 0) !== of(whole))) fail();
  return part;
}
const layerCandles = shape({usable: count, silent: count, gap: count, not_loaded: count});
/** `divide` reads one division of the entries: by shares of targets, or by trades; `undivided` is a run that requires its layers. */
function parseDivisions<T extends object>(value: unknown, layers: Layer[], divide: Parser<T>, undivided = false) {
  const {layers: rows, both} = object(value);
  const each = array(v => {
    const {timeframe_s, condition, bars, candles, ...rest} = object(v);
    return {...parseLayer({timeframe_s, condition, bars}), candles: layerCandles(candles), ...divide(rest)};
  }, MAX_LAYERS)(rows);
  if (each.map(layerKey).join() !== layers.map(layerKey).join() || (both === undefined) !== (undivided || layers.length < 2)) fail();
  return {layers: each, both: both === undefined ? null : divide(both)};
}
export const layerKey = ({timeframe_s, condition, bars}: Layer) => `${timeframe_s}|${condition}|${bars}`;
/** The numbers of the layers a request has, or nothing at all when it has none. */
function parseContext<T extends object, W extends {entries: number}>(value: unknown, layers: Layer[] | null, whole: W | null, divide: (value: unknown, whole: W) => T, undivided = false) {
  if (!layers) return value === undefined ? null : fail();
  if (!whole) return null;
  const {entries, evidence_sha256, ...rest} = object(value);
  if (count(entries) !== whole.entries) fail();
  return {...parseDivisions(rest, layers, v => divide(v, whole), undivided), evidence_sha256: hash(evidence_sha256)};
}
type Divided<T> = {layers: (Layer & {candles: ReturnType<typeof layerCandles>} & T)[]; both: T | null; evidence_sha256: string};
export type HypothesisContext = Divided<Division>;
export type TradesContext = Divided<ReturnType<typeof parseTradeDivision>>;
const undividedLayer = shape({});
/** A run with a plan has its layers told in trades, any other in shares of targets; one that requires them has nothing to divide. */
const contextsOf = (value: unknown, layers: Layer[] | null, required: boolean, {comparison, trades}: Counted) => {
  if (layers && !comparison && !trades) fail();
  return {context: parseContext(value, layers, comparison, parseDivision), tradesContext: required ? null : parseContext(value, layers, trades, parseTradeDivision),
    requiredContext: required ? parseContext(value, layers, trades, undividedLayer, true) : null};
};

// ---- rules every setup shares; its own settings are declared by the catalogue or are plain words and switches
const sharedSpec = {
  direction, zone_tf_s: zoneTimeframe, observation_tf_s: entryTimeframe, target_max_age_us: choice(86_400_000_000), active_limit: between(1, 1_000_000),
  strict_invalidation_close: one(true), strict_target_selection: one(true), target_hit_inclusive: one(true),
  swing_rule: one('strict-window-swing-v1'), window_rule: one('whole-bar-release-half-open-v1', 'trading-bar-release-half-open-v2', 'trading-calendar-release-half-open-v3'),
  priority_rule: one('invalidation-first-ambiguous-target-v1'), target_rule: one('nearest-latest-pivot-freeze-v1'),
  quality_rule: one('unknown-on-gap-reset-swings-v1', 'skip-silence-mark-long-gaps-v2', 'join-closures-tolerate-gaps-v3'), order_rule: one('release-close-swing-bar-zone-v1'),
};
function parseSpec(value: unknown, setup: Setup, body: PinnedRequest & {direction: Direction; parameters: Saved}, level?: LevelHours) {
  const spec = object(value), rest = {...spec};
  const rules = !longLife(setup) ? '-v1' : byCalendar(body.zone_tf_s) ? '-v3' : '-v2';
  const shared = shape(sharedSpec)(Object.fromEntries(Object.keys(sharedSpec).map(name => { delete rest[name]; return [name, spec[name]]; })));
  if (shared.direction !== body.direction || shared.zone_tf_s !== body.zone_tf_s ||
    shared.observation_tf_s !== body.observation_tf_s || setup.id === FIRST_SETUP && shared.active_limit !== 256 ||
    rest.version !== setup.id || [shared.window_rule, shared.quality_rule].some(rule => !rule.endsWith(rules))) fail();
  delete rest.version;
  if (level) {
    const {city, start, end} = level, minute = between(0, 1439), used = shape({city: one(...levelCities), start: minute, end: minute})(rest.level_hours);
    if (used.city !== city || [start, end].some((at, i) => minuteOf(at) !== [used.start, used.end][i])) fail();
    delete rest.level_hours;
  }
  const parameters: Record<string, number> = {};
  for (const p of setup.parameters) {
    const used = body.parameters[p.name] ?? usualValue(p, body);
    if (rest[p.name] !== used) fail();
    parameters[p.name] = used;
    delete rest[p.name];
  }
  if (Object.values(rest).some(v => typeof v !== 'string' && typeof v !== 'boolean')) fail();
  return {...shared, version: setup.id, parameters};
}
/** `setup` is absent in the requests of the first one. */
export class UnknownSetup extends Error { constructor(readonly id: string) { super('unknown_setup'); } }
function setupOf(value: Record<string, unknown>, setups: Setup[]) {
  const id = value.setup === undefined ? FIRST_SETUP : setupId(value.setup);
  return {id, setup: setups.find(s => s.id === id) ?? null};
}
/** What the entries of a run became: shares of targets next to random entries, or with a plan trades in R. */
type Counted = {comparison: HypothesisComparison | null; trades: Trades | null};
function countedOf({comparison, trades}: Record<string, unknown>, planned: boolean, {reached_state, terminal}: HypothesisSummary): Counted {
  if (planned ? comparison !== undefined || trades === undefined : trades !== undefined) fail();
  const found = {comparison: comparison === undefined ? null : hypothesisComparison(comparison), trades: planned ? parseTrades(trades) : null};
  // A plan may trade an entry that had no Swing for a target.
  if (found.comparison && found.comparison.entries !== reached_state.tracking || found.trades && found.trades.entries !== reached_state.tracking + terminal.no_target) fail();
  return found;
}
/** What is saved about one period, whether it is a whole run or one of its years. */
function parsePeriod(value: unknown, setup: Setup, start_us: string, planned: boolean) {
  const {comparison: compared, trades, history: before, ...rest} = object(value);
  const period = shape({
    summary: (v: unknown) => hypothesisSummary(v, setup),
    censored: array(shape({candidate: pattern(/^hypothesis-[a-z]+_[0-9a-f]{64}$/), deadline_us: integer,
      phase: one(...phasesOf(setup), 'tracking'), reason: one('end_of_input')}), 100_000),
    events_sha256: hash, event_count: count,
  })(rest);
  const {summary} = period, counted = countedOf({comparison: compared, trades}, planned, summary);
  if (period.censored.length !== summary.terminal.censored) fail();
  const history = longLife(setup) ? shape({start_us: time, known_from_us: nullable(time)})(before) : before === undefined ? null : fail();
  if (history && (BigInt(history.start_us) > BigInt(start_us) || history.known_from_us !== null &&
    (BigInt(history.known_from_us) <= BigInt(history.start_us) || BigInt(history.known_from_us) > BigInt(start_us)))) fail();
  /** Where the loaded history of a setup with a long life begins, when a part of what it needs is missing. */
  return {...period, ...counted, historyFrom: history?.known_from_us ?? null};
}
type YearBody = PinnedRequest & {years?: number[]};
/** One row for each year of the request, in its order; the total has to be the sum of the rows. */
function parseYearRows(value: unknown, setup: Setup, body: YearBody, layers: Layer[] | null, required: boolean, total: Counted & {summary: HypothesisSummary; event_count: number},
  handed: number) {
  const rows = array(v => {
    const {year, start_us, end_us, grids, context, ...rest} = object(v), range = yearRange(calendarYear(year)), period = parsePeriod(rest, setup, String(range.start), !!total.trades);
    if (!period.comparison && !period.trades || start_us !== String(range.start) || end_us !== String(range.end) || (context === undefined) !== !layers) return fail();
    const {comparison, trades} = period;
    if (layers) parseDivisions<object>(context, layers, v => required ? undividedLayer(v) : trades ? parseTradeDivision(v, trades) : parseDivision(v, comparison!), required);
    return {...period, year: calendarYear(year), grids: parseGrids(grids, setup, body)};
  }, MAX_YEARS)(value);
  if (rows.map(row => row.year).join() !== body.years?.join() || rows.some(row => (row.trades ?? row.comparison)!.profile !== (total.trades ?? total.comparison)!.profile || row.trades?.rules !== total.trades?.rules)) fail();
  // A case that waited from one chosen year into the next is in both rows and once in the total.
  const twice = [total.summary.candidates + handed, total.summary.terminal.censored + handed], last = rows.at(-1)!.summary.terminal.censored;
  const rowsOf = (part: (row: typeof total) => number) => rows.reduce((sum, row) => sum + part(row), 0);
  if (rowsOf(row => row.summary.candidates) !== twice[0] || rowsOf(row => row.summary.terminal.censored) !== twice[1] || last > total.summary.terminal.censored) fail();
  const {long} = total.summary;
  if (long && (rowsOf(row => row.summary.long!.carried_in) !== long.carried_in + handed || rowsOf(row => row.summary.long!.long_gaps.cases) < long.long_gaps.cases ||
    rowsOf(row => row.summary.long!.long_gaps.entries) !== long.long_gaps.entries)) fail();
  // A window belongs to one year, so nothing of it is counted twice.
  const {windows} = total.summary;
  if (windows && (rowsOf(row => row.summary.windows!.total) !== windows.total || levelRefusals.some(why => rowsOf(row => row.summary.windows!.without[why]) !== windows.without[why]))) fail();
  const ofComparison = [(c: HypothesisComparison) => c.entries, (c: HypothesisComparison) => c.compared, (c: HypothesisComparison) => c.days,
    ...entryStates.flatMap(key => (['setup', 'random'] as const).map(group => (c: HypothesisComparison) => c[group].terminal[key]))];
  const sums: [number, (row: typeof total) => number][] = [
    (row: typeof total) => row.event_count,
    ...ofComparison.map(part => (row: typeof total) => row.comparison ? part(row.comparison) : 0),
    ...tradeSums.map(part => (row: typeof total) => row.trades ? part(row.trades) : 0),
    ...(Object.keys(total.summary.terminal) as Outcome[]).filter(key => key !== 'censored').map(key => (row: typeof total) => row.summary.terminal[key] ?? 0),
  ].map(part => [part(total), part]);
  if (sums.some(([all, part]) => rowsOf(part) !== all)) fail();
  return rows;
}
export function parseHypothesisDetail(value: unknown, setups: Setup[]) {
  const {final_rank, request: asked, source, spec, spec_id, source_id, format, years: rows, ...saved} = object(unwrap(value));
  const {setup: _, final_of, years, context: layered, plan: planned, hours, context_required, level_hours, ...fields} = object(asked), {id, setup} = setupOf(object(asked), setups), {context, ...numbers} = saved;
  if (!setup) throw new UnknownSetup(id);
  const request = checkRequest(shape({...requestFields, parameters: savedRules(setup, zoneTimeframe(fields.zone_tf_s))})(fields), years);
  const layers = layersOf(layered, request.zone_tf_s);
  if (!hasPair(setup, request) || layers && !longLife(setup)) fail();
  const plan = planned === undefined ? {} : {plan: savedPlan(planned, setup.known)}, rules = entryRules(hours, context_required, layers, planned !== undefined), required = !!rules.context_required, level = levelOf(level_hours, setup);
  const common = {setup, request: {...request, ...(layers ? {context: layers} : {}), ...plan, ...rules, ...level}, spec: parseSpec(spec, setup, request, level.level_hours), spec_id: pattern(/^hypothesis-spec_[0-9a-f]{64}$/)(spec_id),
    source_id: pattern(/^hypothesis-source_[0-9a-f]{64}$/)(source_id)};
  if (request.years) {
    one('fx-hypothesis-years-v1')(format);
    const {dataset} = shape({dataset: (v: unknown) => v})(source);
    const {comparison, trades, ...rest} = numbers, told = shape({summary: (v: unknown) => hypothesisSummary(v, setup), event_count: count, ...(longLife(setup) ? {handed_over: count} : {})})(rest);
    const total = {...told, ...countedOf({comparison, trades}, planned !== undefined, told.summary)};
    if (!total.comparison && !total.trades || final_of !== undefined || final_rank !== undefined) fail();
    const each = parseYearRows(rows, setup, request, layers, required, total, 'handed_over' in total ? total.handed_over as number : 0);
    // The journal and the bars belong to each year, so the total has none of its own.
    return {...common, summary: total.summary, comparison: total.comparison, trades: total.trades, event_count: total.event_count, historyFrom: null, censored: each.flatMap(row => row.censored), events_sha256: null, final: null,
      ...contextsOf(context, layers, required, total), source: {...parseDataset(dataset, request), grids: []}, years: each};
  }
  one('fx-hypothesis-v1')(format);
  if (rows !== undefined) fail();
  const {dataset, grids} = shape({dataset: (v: unknown) => v, grids: (v: unknown) => v})(source), period = parsePeriod(numbers, setup, request.start_us, planned !== undefined);
  const origin = finalOrigin(final_of, request);
  if ((origin === null) !== (final_rank === undefined)) fail();
  /** Set for a final check only: the run it came from and its place among the final checks of this setup. */
  const final = origin === null ? null : {origin, rank: between(1, 1000)(final_rank)};
  return {...common, ...period, final, ...contextsOf(context, layers, required, period),
    source: {...parseDataset(dataset, request), grids: parseGrids(grids, setup, request)}, years: null};
}
export type HypothesisDetail = ReturnType<typeof parseHypothesisDetail>;
export type HypothesisYear = NonNullable<HypothesisDetail['years']>[number];

// ---- history
const overviewFields = {
  symbol: pattern(/^[A-Z]{6}$/), series_family: fxFamily, direction, zone_tf_s: zoneTimeframe, observation_tf_s: entryTimeframe,
  start_us: time, end_us: time, candidates: count, reached: nullable(count),
  comparison: nullable(shape({compared: count, difference_pp: nullable(points), difference_ci_low_pp: nullable(points), difference_ci_high_pp: nullable(points)})),
};
function parseOverview({final_of, years: chosen, context, plan, hours, context_required, level_hours, trades, ...value}: Record<string, unknown>, setup: Setup) {
  const overview = shape({...overviewFields, parameters: savedRules(setup, zoneTimeframe(value.zone_tf_s))})(value), {comparison} = overview;
  if ((overview.reached ?? 0) > overview.candidates || !hasPair(setup, overview) || BigInt(overview.start_us) >= BigInt(overview.end_us)) fail();
  if (comparison) { checkDifference(comparison); if (comparison.compared > overview.candidates) fail(); }
  const years = yearsOf(chosen, overview), final = finalOrigin(final_of, overview) !== null;
  const layers = layersOf(context, overview.zone_tf_s);
  if (years && final || layers && !longLife(setup)) fail();
  // With a plan the cases end by its trades, so the row has no share of targets.
  const planned = plan === undefined ? null : {plan: savedPlan(plan, setup.known), trades: parseTradesOverview(trades)};
  if (planned ? overview.reached !== null || comparison || planned.trades.trades > overview.candidates : overview.reached === null || trades !== undefined) fail();
  return {...overview, setup, final, ...planned, ...(years ? {years} : {}), ...(layers ? {context: layers} : {}), ...entryRules(hours, context_required, layers, planned !== null), ...levelOf(level_hours, setup)};
}
export type HypothesisOverview = ReturnType<typeof parseOverview>;
/** `overview: null` is a damaged run; `unknown` names a setup this server no longer has, and nothing else of it can be checked. */
export const parseRow = (setups: Setup[]) => (value: unknown) => {
  const {id: run, created_us, ...rest} = object(value), {id, setup} = setupOf(rest, setups);
  const row = {id: uuid(run), created_us: time(created_us), overview: null, unknown: null};
  const names = [...Object.keys(overviewFields), 'parameters'];
  if (names.length === Object.keys(rest).length && names.every(name => rest[name] === null)) return row;
  if (!setup) return {...row, unknown: id};
  const {setup: _, ...fields} = rest;
  return {...row, overview: parseOverview(fields, setup)};
};
export type HypothesisRow = ReturnType<ReturnType<typeof parseRow>>;
export const HISTORY_PAGE = 25;
export function parseHypothesisHistory(value: unknown, setups: Setup[], after: string | null, limit = HISTORY_PAGE) {
  const page = shape({runs: array(parseRow(setups), limit), next_after: nullable(uuid)})(unwrap(value));
  for (const [i, row] of page.runs.entries()) {
    const next = page.runs[i + 1];
    if (row.id === after || next && (BigInt(next.created_us) > BigInt(row.created_us) ||
      next.created_us === row.created_us && next.id >= row.id)) fail();
  }
  if (page.next_after !== null && (page.runs.length !== limit || page.next_after !== page.runs.at(-1)?.id)) fail();
  return page;
}

/** What the page of all runs asks for: a setup, a pair and one kind of result. */
export type RunsFilter = {setup: string | null; symbol: string | null};
/** `r` is told by the trades of a plan, `other` in any other way, `damaged` cannot be read. */
export type RunsResult = 'r' | 'other' | 'damaged';
/** A row says itself whether it belongs to the filter; one without numbers cannot. */
export function checkFiltered<T extends {runs: HypothesisRow[]}>(page: T, {setup, symbol}: RunsFilter, result: RunsResult): T {
  for (const {overview} of page.runs) if (overview && (setup !== null && overview.setup.id !== setup || symbol !== null && overview.symbol !== symbol ||
    result !== 'damaged' && (result === 'r') !== !!overview.plan)) fail();
  return page;
}
const symbolName = pattern(/^[A-Z]{6}$/);
const groupsFields = shape({setups: array(setupId, 1200), symbols: array(symbolName, 1200), counts: shape({r: count, other: count, damaged: count})});
/** What the runs may be filtered by, and how many of each kind the chosen filter has. */
export function parseRunsGroups(value: unknown) {
  const groups = groupsFields(unwrap(value));
  if (!unique(groups.setups) || !unique(groups.symbols) || !groups.setups.length !== !groups.symbols.length) fail();
  return groups;
}
export type RunsGroups = ReturnType<typeof parseRunsGroups>;

// ---- how much was tried: ordinary checks by what their intervals said, final checks apart
const tried = {variants: count, checks: count, above_zero: count, below_zero: count, includes_zero: count, no_interval: count, finals: count};
type Tried = Record<keyof typeof tried, number>;
export function parseTrials(value: unknown) {
  const {setups, total} = shape({setups: array(shape({setup: setupId, ...tried}), 1200), total: shape({...tried, unreadable: count})})(unwrap(value));
  const adds = (t: Tried) => t.above_zero + t.below_zero + t.includes_zero + t.no_interval === t.checks && t.variants <= t.checks;
  if (![...setups, total].every(adds) || !unique(setups.map(s => s.setup))) fail();
  for (const name of Object.keys(tried) as (keyof Tried)[]) if (setups.reduce((sum, s) => sum + s[name], 0) !== total[name]) fail();
  return {setups, total};
}
export type Trials = ReturnType<typeof parseTrials>;

// ---- whether a saved run may go to the reserved year, and the exact request that does it
/** The server sends every parameter; null is the one it chooses itself, and a request simply leaves it out. */
function finalRequest(value: unknown) {
  const {parameters, ...rest} = object(value);
  return hypothesisBody({...rest, parameters: Object.fromEntries(Object.entries(object(parameters)).filter(([, v]) => v !== null))});
}
export function parseFinalCheck(value: unknown, origin: string) {
  const check = shape({holdout: one(HOLDOUT), reason: nullable(reason), run_id: nullable(uuid), request: nullable(finalRequest)})(unwrap(value));
  if ((check.reason === null) !== (check.request !== null) || (check.reason === 'final_exists') !== (check.run_id !== null) ||
    check.request && check.request.final_of !== origin) fail();
  return check;
}
export type FinalCheck = ReturnType<typeof parseFinalCheck>;

// ---- the calendar years each series has, for the form
const parseYear = shape({year: calendarYear, whole: one(true, false), reserved: one(true, false)});
export type LoadedYear = ReturnType<typeof parseYear>;
export function parseYears(value: unknown) {
  const {series} = shape({series: array(shape({series_id: fxSeriesRef.series_id, revision_id: uuid, years: array(parseYear, 130)}), 64)})(unwrap(value));
  if (!unique(series.map(s => s.series_id)) || series.some(({years}) => !growing(years.map(y => y.year)) ||
    years.some(({year, reserved}) => reserved !== yearRange(year).end > RESERVED_START))) fail();
  return series;
}
export type SeriesYears = ReturnType<typeof parseYears>[number];

// ---- requests
const base = '/research/hypotheses';
const get = (path: string, signal: AbortSignal) => request(base + path, signal, undefined, undefined, 'v2');
export async function hypothesisSetups(signal: AbortSignal) {
  return parseCatalogue(await get('/setups', signal));
}
export async function hypothesisYears(signal: AbortSignal) {
  return parseYears(await get('/years', signal));
}
export async function hypothesisStart(value: HypothesisBody, key: string) {
  return parseHypothesisJob(await request(base + '/jobs', undefined, hypothesisBody(value), uuid(key), 'v2'));
}
export async function hypothesisJob(id: string, signal: AbortSignal) {
  return parseHypothesisJob(await get('/jobs/' + uuid(id), signal), id);
}
export async function hypothesisCancel(id: string) {
  return parseHypothesisJob(await request(`${base}/jobs/${uuid(id)}/cancel`, undefined, {}, undefined, 'v2'), id);
}
export async function hypothesisHistory(setups: Setup[], after: string | null, signal: AbortSignal) {
  return parseHypothesisHistory(await get('/history?' + new URLSearchParams({
    limit: String(HISTORY_PAGE), ...(after === null ? {} : {after: uuid(after)})}), signal), setups, after);
}
const chosen = ({setup, symbol}: RunsFilter) => ({...(setup === null ? {} : {setup: setupId(setup)}), ...(symbol === null ? {} : {symbol: symbolName(symbol)})});
export async function hypothesisRuns(setups: Setup[], filter: RunsFilter, result: RunsResult, after: string | null, signal: AbortSignal) {
  return checkFiltered(parseHypothesisHistory(await get('/history?' + new URLSearchParams({
    limit: String(HISTORY_PAGE), result, ...chosen(filter), ...(after === null ? {} : {after: uuid(after)})}), signal), setups, after), filter, result);
}
export async function hypothesisRunsGroups(filter: RunsFilter, signal: AbortSignal) {
  const asked = String(new URLSearchParams(chosen(filter)));
  return parseRunsGroups(await get('/history-groups' + (asked && '?' + asked), signal));
}
export async function hypothesisDetail(setups: Setup[], id: string, signal: AbortSignal) {
  return parseHypothesisDetail(await get('/history/' + uuid(id), signal), setups);
}
export async function hypothesisTrials(signal: AbortSignal) {
  return parseTrials(await get('/trials', signal));
}
export async function hypothesisFinalCheck(id: string, signal: AbortSignal) {
  return parseFinalCheck(await get(`/history/${uuid(id)}/final`, signal), id);
}

const notCreated = ['job_busy', 'study_job_limit', 'disk_capacity', 'disk_free_floor', 'study_unavailable', 'fx_study_insufficient_coverage',
  'reserved_period', 'years_not_loaded', 'final_origin_unavailable', 'final_mismatch', 'final_no_interval', 'final_exists', 'final_data_incomplete'];
/**
 * What a failed launch request proves. The server looks for a run with the same key before any of the refusals,
 * so those codes mean "nothing was created"; everything else, a lost answer and 5xx included, proves nothing.
 */
export function launchFailure(error: unknown): 'rejected' | 'conflict' | 'unknown' {
  if (!(error instanceof ApiError)) return 'unknown';
  if (error.status === 409 && error.code === 'idempotency_conflict') return 'conflict';
  return error.status === 409 && notCreated.includes(error.code) || error.status === 422 && error.code === 'invalid_parameters'
    ? 'rejected' : 'unknown';
}
