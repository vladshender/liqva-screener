import { ApiError, integer, object, request, text } from './client';
import { fxFamily, fxSeriesRef, parseFxProfile } from './fxSeries';
import { array, hash, one, pattern, shape, uuid } from './native';

const fail = (): never => { throw Error('invalid_response'); };
type Parser<T> = (value: unknown) => T;
const nullable = <T>(parse: Parser<T>): Parser<T | null> => v => v === null ? null : parse(v);
const between = (min: number, max: number) => (v: unknown) =>
  typeof v === 'number' && Number.isInteger(v) && v >= min && v <= max ? v : fail();
const choice = <const T extends number>(...values: T[]) => (v: unknown): T => values.includes(v as T) ? v as T : fail();
const time = (v: unknown) => {
  const s = integer(v);
  return BigInt(s) <= 4102444800000000n ? s : fail();
};
/** Every value must be present and every key known; `T` names the keys in display order. */
const tally = <const K extends string, T>(keys: readonly K[], parse: Parser<T>) =>
  shape(Object.fromEntries(keys.map(key => [key, parse])) as Record<K, Parser<T>>);

const DAY_US = 86_400_000_000n;
/** The latest end the server accepts: one calendar year of the UTC start date, 29 February → 28 February. */
export function yearEnd(start: bigint): bigint {
  const date = new Date(Number(start / DAY_US) * 86_400_000);
  const month = date.getUTCMonth(), day = date.getUTCDate();
  const next = Date.UTC(date.getUTCFullYear() + 1, month, month === 1 && day === 29 ? 28 : day);
  return start + BigInt((next - date.getTime()) / 86_400_000) * DAY_US;
}

export const direction = one('long', 'short');
export const zoneTimeframe = choice(300, 3600);
export type Direction = ReturnType<typeof direction>;
export type ZoneTimeframe = ReturnType<typeof zoneTimeframe>;
export const defaultReturnBars = (zone: ZoneTimeframe) => zone === 3600 ? 288 : 48;

export const limits = {window: [1, 2880], swing: [1, 32], numerator: [0, 1000], denominator: [1, 1000]} as const;
const windowBars = between(...limits.window), swingBars = between(...limits.swing);
const ruleFields = {
  rejection_bars: windowBars, target_bars: windowBars, swing_left: swingBars, swing_right: swingBars,
  wick_numerator: between(...limits.numerator), wick_denominator: between(...limits.denominator),
};
const parseRules = shape(ruleFields);
type Rules = ReturnType<typeof parseRules> & {return_bars?: number};
const sourceFields = {series_family: fxFamily, ...fxSeriesRef};
const requestFields = {
  ...sourceFields, start_us: time, end_us: time, direction, zone_tf_s: zoneTimeframe, observation_tf_s: choice(300),
};
type RequestFields = {start_us: string; end_us: string; zone_tf_s: ZoneTimeframe;
  parameters: Pick<Rules, 'wick_numerator' | 'wick_denominator'>};
function checkRequest<T extends RequestFields>(body: T): T {
  const start = BigInt(body.start_us), end = BigInt(body.end_us), step = BigInt(body.zone_tf_s) * 1_000_000n;
  if (start >= end || end > yearEnd(start) || start % step || end % step ||
    body.parameters.wick_numerator > body.parameters.wick_denominator) fail();
  return body;
}
/** `return_bars` stays absent until the user changes it: the server picks 48 or 288 itself. */
export function hypothesisBody(value: unknown) {
  return checkRequest(shape({...requestFields, parameters: (v: unknown): Rules => {
    const {return_bars, ...rest} = object(v);
    return {...(return_bars === undefined ? {} : {return_bars: windowBars(return_bars)}), ...parseRules(rest)};
  }})(value));
}
export type HypothesisBody = ReturnType<typeof hypothesisBody>;

function unwrap(value: unknown): unknown {
  return shape({data: (v: unknown) => v, meta: shape({request_id: uuid, truncated: one(false)})})(value).data;
}

// ---- input evidence shared by the check and the saved result
const datasetFields = {
  instrument_id: pattern(/^i2_[0-9a-f]{64}$/), ...fxSeriesRef, identity_json: text, provenance_json: one('{}'), pin_id: one(null),
};
const count = between(0, 1_000_000_000);
const parseGrid = shape({
  timeframe_s: zoneTimeframe, session_bars: count, usable_bars: count, warmup_start_us: time,
  profile: one('fx-study-bar-admission-v1'), release_policy: one('fx-monotone-bar-release-v1'),
  calendar: one('fx-market-calendar-v1'), gap_rule: one('fx-gap-rule-v1'),
});
export type HypothesisGrid = ReturnType<typeof parseGrid>;
type PinnedRequest = Pick<HypothesisBody, keyof typeof sourceFields | 'zone_tf_s'>;
function parseSource(value: unknown, body: PinnedRequest) {
  const {dataset, grids} = shape({dataset: shape(datasetFields), grids: array(parseGrid, 2)})(value);
  if (dataset.series_id !== body.series_id || dataset.revision_id !== body.revision_id ||
    dataset.manifest_sha256 !== body.manifest_sha256) fail();
  if (grids.map(g => g.timeframe_s).join() !== (body.zone_tf_s === 3600 ? '300,3600' : '300')) fail();
  for (const {session_bars, usable_bars} of grids) {
    if (!session_bars || usable_bars > session_bars || usable_bars * 100 < 90 * session_bars) fail();
  }
  return {dataset, grids, profile: parseFxProfile(JSON.parse(dataset.identity_json), body.series_family)};
}
const reason = pattern(/^[a-z][a-z0-9_]{0,127}$/);
const message = (v: unknown) => { const s = text(v); return s.trim() && s.length <= 512 ? s : fail(); };

export function parsePreflight(value: unknown, body: HypothesisBody) {
  const data = object(unwrap(value));
  if (data.available === true) {
    const {source} = shape({available: one(true), reason: one(null), source: (v: unknown) => parseSource(v, body)})(data);
    return {available: true as const, source};
  }
  const refusal = {available: one(false), reason};
  const {message: note, ...rest} = data;
  return {...shape(refusal)(rest), available: false as const, message: note === undefined ? null : message(note)};
}
export type HypothesisPreflight = ReturnType<typeof parsePreflight>;

// ---- jobs
const states = ['running', 'cancel_requested', 'succeeded', 'failed', 'cancelled', 'interrupted'] as const;
const stages = ['reading', 'evaluating', 'writing'] as const;
export type HypothesisStage = typeof stages[number];
const jobFields = shape({
  job_id: uuid, state: one(...states), stage: one(...states, ...stages), run_id: nullable(uuid),
  created_us: time, updated_us: time, error_code: nullable(reason), message: nullable(message),
  progress: nullable(shape({stage: one(...stages), timeframe_s: zoneTimeframe, through_us: time})),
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
export type Outcome = typeof outcomes[number];
export const steps = ['await_return', 'await_rejection', 'confirmed', 'tracking', 'reached'] as const;
export type Step = typeof steps[number];
const active = ['await_return', 'await_rejection', 'tracking'] as const;
const stateKeys = [...active, 'confirmed', ...outcomes] as const;
const share = shape({numerator: count, denominator: count});
const quartile = pattern(/^(0|[1-9][0-9]{0,8})(\.[0-9]{1,2})?$/);
const parseSummary = shape({
  candidates: count, reached_state: tally(stateKeys, count), terminal: tally(outcomes, count), censored_phase: tally(active, count),
  reached_share: tally(stateKeys, share), terminal_share: tally(outcomes, share),
  bars_to_target: shape({observations: count, p25: nullable(quartile), median: nullable(quartile), p75: nullable(quartile)}),
  interpretation: text,
});
/** Exact hundredths of a bar; the wire value is a decimal string and never becomes a float. */
export function hundredths(value: string): bigint {
  const [whole, part = ''] = value.split('.');
  return BigInt(whole) * 100n + BigInt(part.padEnd(2, '0'));
}
export function hypothesisSummary(value: unknown) {
  const s = parseSummary(value), {candidates, reached_state, terminal, bars_to_target: bars} = s;
  if (outcomes.reduce((sum, key) => sum + terminal[key], 0) !== candidates || reached_state.await_return !== candidates) fail();
  if (steps.some((step, i) => i > 0 && reached_state[step] > reached_state[steps[i - 1]])) fail();
  if (outcomes.some(key => reached_state[key] !== terminal[key]) || terminal.reached !== bars.observations) fail();
  if (active.reduce((sum, key) => sum + s.censored_phase[key], 0) !== terminal.censored) fail();
  for (const [counts, shares] of [[reached_state, s.reached_share], [terminal, s.terminal_share]] as const) {
    for (const [key, part] of Object.entries(shares)) {
      if (part.denominator !== candidates || part.numerator !== (counts as Record<string, number>)[key]) fail();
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
  return s;
}
export type HypothesisSummary = ReturnType<typeof hypothesisSummary>;

// ---- entries against random candles; runs saved before it was introduced do not have it
const entryStates = ['reached', 'invalidated', 'ambiguous', 'expired', 'market_closed', 'unknown', 'censored'] as const;
const entryGroup = shape({terminal: tally(entryStates, count), reached_share: share});
const points = pattern(/^-?(0|[1-9][0-9]{0,2})\.[0-9]{12}$/), positive = pattern(/^(0|[1-9][0-9]{0,8})\.[0-9]{1,9}$/);
const comparisonFields = shape({
  profile: one('same-hour-20-paired-day-bootstrap-2000-p2.5-p97.5-min30-v1'), entries: count, compared: count, random_per_entry: choice(20),
  excluded: shape({no_stop_distance: count, few_random_candles: count}), setup: entryGroup, random: entryGroup,
  difference_pp: nullable(points), difference_ci_low_pp: nullable(points), difference_ci_high_pp: nullable(points),
  difference_ci_reason: nullable(one('insufficient_days')), days: count,
  median_target_distance: nullable(positive), median_stop_distance: nullable(positive), median_target_to_stop: nullable(positive), limits: text,
});
export function hypothesisComparison(value: unknown) {
  const c = comparisonFields(value), {compared, difference_ci_low_pp: low, difference_ci_high_pp: high} = c;
  if (c.entries !== compared + c.excluded.no_stop_distance + c.excluded.few_random_candles || c.days > compared) fail();
  for (const [group, size] of [[c.setup, compared], [c.random, compared * c.random_per_entry]] as const) {
    if (entryStates.reduce((sum, key) => sum + group.terminal[key], 0) !== size || group.reached_share.denominator !== size ||
      group.reached_share.numerator !== group.terminal.reached) fail();
  }
  if ([c.difference_pp, c.median_target_distance, c.median_stop_distance, c.median_target_to_stop].some(v => (v === null) !== (compared === 0))) fail();
  if ((low === null) !== (high === null) || (low === null) !== (c.difference_ci_reason !== null) ||
    low !== null && high !== null && Number(low) > Number(high)) fail();
  return c;
}
export type HypothesisComparison = ReturnType<typeof hypothesisComparison>;

const specFields = shape({
  direction, zone_tf_s: zoneTimeframe, observation_tf_s: choice(300), return_bars: windowBars, ...ruleFields,
  target_max_age_us: choice(86_400_000_000), active_limit: choice(256),
  return_inclusive: one(true), require_zone_contact: one(true), strict_rejection_close: one(true),
  strict_invalidation_close: one(true), strict_target_selection: one(true), target_hit_inclusive: one(true),
  version: one('fvg-retest-rejection-swing-v1'), fvg_rule: one('strict-three-candle-fvg-v1'), swing_rule: one('strict-window-swing-v1'),
  window_rule: one('whole-bar-release-half-open-v1'), priority_rule: one('invalidation-first-ambiguous-target-v1'),
  target_rule: one('nearest-latest-pivot-freeze-v1'), quality_rule: one('unknown-on-gap-reset-swings-v1'),
  order_rule: one('release-close-swing-bar-zone-v1'),
});
/** Saved parameters always name `return_bars`; null means the usual value for the zone timeframe. */
const savedRules = shape({...ruleFields, return_bars: nullable(windowBars)});
export type SavedRules = ReturnType<typeof savedRules>;
const savedRequest = (v: unknown) => checkRequest(shape({...requestFields, parameters: savedRules})(v));
const parseDetail = shape({
  format: one('fx-hypothesis-v1'), request: savedRequest, spec: specFields, spec_id: pattern(/^hypothesis-spec_[0-9a-f]{64}$/),
  source_id: pattern(/^hypothesis-source_[0-9a-f]{64}$/), source: (v: unknown) => v, summary: hypothesisSummary,
  censored: array(shape({candidate: pattern(/^hypothesis-zone_[0-9a-f]{64}$/), deadline_us: integer,
    phase: one(...active), reason: one('end_of_input')}), 100_000),
  events_sha256: hash, event_count: count,
});
export function parseHypothesisDetail(value: unknown) {
  const {comparison: compared, ...saved} = object(unwrap(value));
  const detail = parseDetail(saved), {request: body, spec, summary} = detail;
  const comparison = compared === undefined ? null : hypothesisComparison(compared);
  const {return_bars, ...rules} = body.parameters;
  const expected: Record<string, unknown> = {...rules, return_bars: return_bars ?? defaultReturnBars(body.zone_tf_s),
    direction: body.direction, zone_tf_s: body.zone_tf_s};
  if (Object.entries(expected).some(([key, v]) => spec[key as keyof typeof spec] !== v) ||
    detail.censored.length !== summary.terminal.censored || comparison && comparison.entries !== summary.reached_state.tracking) fail();
  return {...detail, comparison, source: parseSource(detail.source, body)};
}
export type HypothesisDetail = ReturnType<typeof parseHypothesisDetail>;

// ---- history
const overviewFields = {
  symbol: pattern(/^[A-Z]{6}$/), series_family: fxFamily, direction, zone_tf_s: zoneTimeframe, observation_tf_s: choice(300),
  start_us: time, end_us: time, parameters: savedRules, candidates: count, reached: count,
};
const parseOverview = shape(overviewFields);
export type HypothesisOverview = ReturnType<typeof parseOverview>;
const setupId = pattern(/^[a-z][a-z0-9-]{0,63}-v[1-9][0-9]{0,3}$/);
const parseRow = (value: unknown) => {
  const {id, created_us, setup, ...rest} = object(value);
  if (setup !== undefined) return {id: uuid(id), created_us: time(created_us), overview: null, setup: setupId(setup)};
  const damaged = Object.keys(overviewFields).length === Object.keys(rest).length &&
    Object.keys(overviewFields).every(key => rest[key] === null);
  const overview = damaged ? null : parseOverview(rest);
  if (overview && (overview.reached > overview.candidates || BigInt(overview.start_us) >= BigInt(overview.end_us) ||
    overview.parameters.wick_numerator > overview.parameters.wick_denominator)) fail();
  return {id: uuid(id), created_us: time(created_us), overview, setup: null};
};
export type HypothesisRow = ReturnType<typeof parseRow>;
export const HISTORY_PAGE = 25;
export function parseHypothesisHistory(value: unknown, after: string | null, limit = HISTORY_PAGE) {
  const page = shape({runs: array(parseRow, limit), next_after: nullable(uuid)})(unwrap(value));
  for (const [i, row] of page.runs.entries()) {
    const next = page.runs[i + 1];
    if (row.id === after || next && (BigInt(next.created_us) > BigInt(row.created_us) ||
      next.created_us === row.created_us && next.id >= row.id)) fail();
  }
  if (page.next_after !== null && (page.runs.length !== limit || page.next_after !== page.runs.at(-1)?.id)) fail();
  // This screen knows one setup, whose rows do not name it. Runs of the others keep their place in the paging only.
  return {...page, runs: page.runs.filter(row => row.setup === null)};
}

// ---- requests
const base = '/research/hypotheses';
const get = (path: string, signal: AbortSignal) => request(base + path, signal, undefined, undefined, 'v2');
/** No signal on purpose: the server reads the period to the end even when the browser gives up on it. */
export async function hypothesisPreflight(value: HypothesisBody) {
  const body = hypothesisBody(value);
  return parsePreflight(await request(base + '/preflight', undefined, body, undefined, 'v2'), body);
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
export async function hypothesisHistory(after: string | null, signal: AbortSignal) {
  return parseHypothesisHistory(await get('/history?' + new URLSearchParams({
    limit: String(HISTORY_PAGE), ...(after === null ? {} : {after: uuid(after)})}), signal), after);
}
export async function hypothesisDetail(id: string, signal: AbortSignal) {
  return parseHypothesisDetail(await get('/history/' + uuid(id), signal));
}

const notCreated = ['job_busy', 'study_job_limit', 'disk_capacity', 'disk_free_floor', 'study_unavailable', 'fx_study_insufficient_coverage'];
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
