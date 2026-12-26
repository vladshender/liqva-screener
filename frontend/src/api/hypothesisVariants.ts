import { object, request } from './client';
import { entryHours, levelHours, parseRow, requiredLayers, unwrap, UnknownSetup, type Setup } from './hypotheses';
import { checkDifference, differenceFields, inR, parseTrades, type Trades } from './hypothesisTrades';
import { array, one, pattern, shape, uuid } from './native';
import { between, count, fail, nullable, pointUnits, unique } from './wire';

/** Two saved runs with a plan next to each other. The server decides which of them was earlier and what may be compared. */
const code = pattern(/^[a-z][a-z0-9_]{0,127}$/), name = pattern(/^[a-z][a-z0-9_]{0,63}$/);
const versioned = pattern(/^[a-z][a-z0-9-]{0,63}-v[1-9][0-9]{0,3}$/), whole = between(-1_000_000_000, 1_000_000_000);
/** The server reads every trade and event of both runs, so this takes longer than other answers. */
const TIMEOUT = 180_000;
/** As many saved runs as there can be. */
const MOST = 1000;

export function parseComparable(value: unknown, setups: Setup[], id: string) {
  const found = shape({reason: nullable(code), runs: array(parseRow(setups), MOST)})(unwrap(value));
  if (found.reason !== null && found.runs.length || !unique(found.runs.map(run => run.id)) ||
    found.runs.some(run => run.id === id || run.overview && (!run.overview.plan || run.overview.final))) fail();
  return found;
}
export type Comparable = ReturnType<typeof parseComparable>;

// ---- one of the two runs: its history row and the saved result of its trades
const parseVariant = (setups: Setup[]) => (value: unknown) => {
  const {result, ...rest} = object(value), {id, created_us, overview, unknown} = parseRow(setups)(rest);
  if (unknown !== null) throw new UnknownSetup(unknown);
  if (!overview?.plan || !overview.trades || overview.final) return fail();
  const trades = parseTrades(result), {trades: told} = overview;
  if (told.trades !== trades.trades || told.after_spread !== (trades.net !== null) || told.mean_r !== (trades.net ?? trades.gross).mean_r) fail();
  return {id, created_us, overview, plan: overview.plan, trades};
};
export type Variant = ReturnType<ReturnType<typeof parseVariant>>;

// ---- what differs between them
const fields = ['setup', 'zone_tf_s', 'observation_tf_s', 'parameter', 'plan', 'plan_parameter', 'hours', 'context', 'level_hours'] as const;
const parseChange = (value: unknown) => {
  const {field, name: of, was, became} = shape({field: one(...fields), name: nullable(name), was: (v: unknown) => v, became: (v: unknown) => v})(value);
  if ((of !== null) !== (field === 'parameter' || field === 'plan_parameter')) fail();
  // A number that only one of the two setups or plans has is null in the other.
  if (field === 'hours' || field === 'context') {
    // Without them: the whole day, or no larger timeframe an entry needs.
    if (JSON.stringify(was) === JSON.stringify(became)) fail();
    if (field === 'hours') return {field, name: null, was: nullable(entryHours)(was), became: nullable(entryHours)(became)};
    return {field, name: null, was: nullable(requiredLayers)(was), became: nullable(requiredLayers)(became)};
  }
  // Without them: the level of the setup is not from hours.
  if (field === 'level_hours') return JSON.stringify(was) === JSON.stringify(became) ? fail() :
    {field, name: null, was: nullable(levelHours)(was), became: nullable(levelHours)(became)};
  const read = field === 'setup' || field === 'plan' ? versioned : of === null ? between(60, 2_592_000) : nullable(whole);
  const change = {field, name: of, was: read(was), became: read(became)};
  return change.was === change.became ? fail() : change;
};
export type Change = ReturnType<typeof parseChange>;

// ---- the numbers
type Unit = 'days' | 'weeks';
/** The later run minus the earlier one; `was` and `became` are how many days or weeks of each its interval is made of. */
function parseDifference(value: unknown, unit: Unit) {
  const {[`was_${unit}`]: was, [`became_${unit}`]: became, ...rest} = object(value), found = shape(differenceFields)(rest);
  checkDifference(found);
  if (found.difference_r === null && found.difference_ci_low_r !== null) fail();
  return {...found, was: count(was), became: count(became)};
}
export type VariantDifference = ReturnType<typeof parseDifference>;
const only = shape({trades: count, mean_r: nullable(inR)}), told = shape({known: count, mean_r: nullable(inR)});
const parseGroups = shape({common: shape({trades: count, was_mean_r: nullable(inR), became_mean_r: nullable(inR)}), removed: only, added: only});
const parseYears = shape({
  rows: array(shape({year: between(1970, 2099), was: told, became: told, difference_r: nullable(inR)}), 30), compared: count, better: count,
});
const places = {above_zero: 'better', below_zero: 'worse', includes_zero: 'no_difference', no_interval: 'not_enough'} as const;
const place = (low: string | null, high: string | null): keyof typeof places => low === null || high === null ? 'no_interval' :
  pointUnits(low) > 0n ? 'above_zero' : pointUnits(high) < 0n ? 'below_zero' : 'includes_zero';
export type Verdict = typeof places[keyof typeof places];
/** The difference is rounded after the subtraction, so its last digit may be one apart from that of the rounded means. */
const apart = (was: string | null, became: string | null, difference: string | null) => was === null || became === null ? difference === null :
  difference !== null && [-1n, 0n, 1n].includes(pointUnits(became) - pointUnits(was) - pointUnits(difference));
/** The side everything here is about: after the spread, unless one of the runs has none. */
const sideOf = (trades: Trades, after: boolean) => after ? trades.net ?? fail() : trades.gross;

const answer = shape({
  unchanged: one(true, false), was: (v: unknown) => v, became: (v: unknown) => v, changes: array(parseChange, 200), after_spread: one(true, false), reason: nullable(code),
  interval_unit: one('days', 'weeks'), verdict: nullable(one('better', 'worse', 'no_difference', 'not_enough')), difference: (v: unknown) => v,
  against_random: (v: unknown) => v, sum_r: shape({was: nullable(inR), became: nullable(inR)}), groups: parseGroups, years: nullable(parseYears),
  became_interval: nullable(one('above_zero', 'below_zero', 'includes_zero', 'no_interval')),
  tried: array(shape({setup: versioned, variants: count}), 2),
});
function parseComparison(value: unknown, setups: Setup[]) {
  const all = answer(value), {changes, after_spread: after, reason, verdict, sum_r, groups, years, tried} = all;
  const was = parseVariant(setups)(all.was), became = parseVariant(setups)(all.became), one = was.overview, two = became.overview;
  const difference = parseDifference(all.difference, all.interval_unit), against = parseDifference(all.against_random, all.interval_unit);
  if (one.symbol !== two.symbol || one.direction !== two.direction || one.series_family !== two.series_family || one.start_us !== two.start_us || one.end_us !== two.end_us ||
    BigInt(was.created_us) > BigInt(became.created_us) || !changes.length) fail();
  if (after !== (was.trades.net !== null && became.trades.net !== null) || after !== (reason === null) ||
    verdict !== (after ? places[place(difference.difference_ci_low_r, difference.difference_ci_high_r)] : null)) fail();
  const first = sideOf(was.trades, after), second = sideOf(became.trades, after), {common, removed, added} = groups;
  if (after ? !apart(first.mean_r, second.mean_r, difference.difference_r) : difference.difference_r !== null || against.difference_r !== null) fail();
  // Every trade with a known end is in one group of its own run.
  if (common.trades + removed.trades !== first.known || common.trades + added.trades !== second.known ||
    [[common.was_mean_r, common.trades], [common.became_mean_r, common.trades], [removed.mean_r, removed.trades], [added.mean_r, added.trades],
      [sum_r.was, first.known], [sum_r.became, second.known]].some(([mean, trades]) => (mean === null) !== (trades === 0))) fail();
  // The same trades with the same results have nothing apart in any number.
  if (all.unchanged && (!was.trades.trades || was.trades.trades !== became.trades.trades || removed.trades || added.trades || common.was_mean_r !== common.became_mean_r ||
    difference.difference_r !== null && pointUnits(difference.difference_r) !== 0n)) fail();
  if ((years === null) !== !(one.years && two.years)) fail();
  if (years) {
    const signs = years.rows.flatMap(({difference_r: d}) => d === null ? [] : [pointUnits(d) > 0n]);
    if (years.rows.map(row => row.year).join() !== one.years!.join() || years.compared !== signs.length || years.better > signs.length || years.better < signs.filter(Boolean).length ||
      years.rows.some(row => !apart(row.was.mean_r, row.became.mean_r, row.difference_r) || (row.was.mean_r === null) !== (row.was.known === 0) || (row.became.mean_r === null) !== (row.became.known === 0)) ||
      years.rows.reduce((sum, row) => sum + row.was.known, 0) !== first.known || years.rows.reduce((sum, row) => sum + row.became.known, 0) !== second.known) fail();
  }
  const {net} = became.trades;
  if (all.became_interval !== (net ? place(net.mean_ci_low_r, net.mean_ci_high_r) : null)) fail();
  if (tried.map(t => t.setup).join() !== [...new Set([one.setup.id, two.setup.id])].join()) fail();
  return {was, became, changes, after, verdict, unchanged: all.unchanged, unit: all.interval_unit, difference, against, sum_r, groups, years, tried};
}
export type VariantComparison = ReturnType<typeof parseComparison>;
/** Either a comparison or the reason why there cannot be one. */
export function parseVariants(value: unknown, setups: Setup[], ids: [string, string]) {
  const {reason, comparison} = shape({reason: nullable(code), comparison: nullable(v => parseComparison(v, setups))})(unwrap(value));
  if ((reason === null) !== (comparison !== null) || comparison && [comparison.was.id, comparison.became.id].sort().join() !== [...ids].sort().join()) fail();
  return {reason, comparison};
}

const get = (path: string, signal: AbortSignal) => request('/research/hypotheses/history/' + path, signal, undefined, undefined, 'v2', TIMEOUT);
export async function comparableRuns(setups: Setup[], id: string, signal: AbortSignal) {
  return parseComparable(await get(`${uuid(id)}/comparable`, signal), setups, id);
}
export async function hypothesisVariants(setups: Setup[], id: string, other: string, signal: AbortSignal) {
  return parseVariants(await get(`${uuid(id)}/comparison/${uuid(other)}`, signal), setups, [id, other]);
}
