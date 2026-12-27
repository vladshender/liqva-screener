import { array, hash, one, pattern, shape } from './native';
import { object, text } from './client';
import { between, checkInterval, count, fail, nullable, pointUnits, share, tally, unique, type Parser } from './wire';

// ---- plans of a trade: names, numbers and reasons of every plan come from the catalogue
const planId = pattern(/^[a-z][a-z0-9-]{0,63}-v[1-9][0-9]{0,3}$/), key = pattern(/^[a-z][a-z0-9_]{0,63}$/);
const label = (v: unknown) => { const s = text(v); return s.trim() ? s : fail(); };
const whole = between(-1_000_000_000, 1_000_000_000);
/** Which shared fields of the form a setup or a plan reads; a catalogue that does not say gets all of them. */
export const parseUses = shape({setup_timeframe: one(true, false), swing: one(true, false)});
export type Uses = ReturnType<typeof parseUses>;
export const everyField: Uses = {setup_timeframe: true, swing: true};
const planFields = shape({
  id: planId, name: label, short: label, choice: label, description: label, target_long: nullable(label), target_short: nullable(label), through_close: one(true, false), uses: parseUses,
  parameters: array(shape({name: key, label, note: label, default: whole, minimum: whole, maximum: whole, words: array(label, 200)}), 20),
  reasons: (v: unknown) => Object.fromEntries(Object.entries(object(v)).map(([name, why]) => [key(name), label(why)])),
});
/** An older answer has no sentence about the target and no words for its numbers. */
const parsePlan = (value: unknown) => {
  const plan = object(value);
  return planFields({uses: everyField, target_long: null, target_short: null, ...plan, parameters: array(item => ({words: [], ...object(item)}), 20)(plan.parameters)});
};
export type Plan = ReturnType<typeof parsePlan>;
export type PlanParameter = Plan['parameters'][number];
export function parsePlans(value: unknown): Plan[] {
  const plans = array(parsePlan, 200)(value);
  if (!unique(plans.map(p => p.id)) || plans.some(({parameters, short, choice, target_long, target_short}) => !unique(parameters.map(p => p.name)) ||
    parameters.some(p => p.default < p.minimum || p.default > p.maximum) ||
    parameters.some(p => p.words.length !== 0 && p.words.length !== p.maximum - p.minimum + 1) ||
    [...(short + choice + (target_long ?? '') + (target_short ?? '')).matchAll(/\{([^}]*)\}/g)].some(([, name]) => !parameters.some(p => p.name === name)))) fail();
  return plans;
}

/** The plan of a request: the structure only, because a saved run may have a plan the catalogue no longer has. */
export function chosenPlan(value: unknown) {
  const {id, parameters} = shape({id: planId, parameters: object})(value);
  return {id, parameters: Object.fromEntries(Object.entries(parameters).sort(([a], [b]) => a < b ? -1 : 1).map(([name, v]) => [key(name), whole(v)]))};
}
export type ChosenPlan = ReturnType<typeof chosenPlan>;
/** A saved plan that the catalogue has keeps its numbers within the limits. */
export function savedPlan(value: unknown, plans: Plan[]): ChosenPlan {
  const chosen = chosenPlan(value), known = plans.find(p => p.id === chosen.id);
  if (known && (Object.keys(chosen.parameters).length !== known.parameters.length ||
    known.parameters.some(({name, minimum, maximum}) => !(chosen.parameters[name] >= minimum && chosen.parameters[name] <= maximum)))) fail();
  return chosen;
}
export const samePlan = (a: ChosenPlan | undefined, b: ChosenPlan | undefined) =>
  JSON.stringify(a && chosenPlan(a)) === JSON.stringify(b && chosenPlan(b));

// ---- the result of trades in R, exact decimal strings
export const tradeEnds = ['target', 'stop', 'time', 'market_closed', 'unknown'] as const;
export type TradeEnd = typeof tradeEnds[number];
export const inR = pattern(/^-?(0|[1-9][0-9]{0,8})\.[0-9]{12}$/), pips = pattern(/^(0|[1-9][0-9]{0,8})\.[0-9]{4}$/);
const sideFields = {
  ends: tally(tradeEnds, count), doubtful: count, known: count, mean_r: nullable(inR), median_r: nullable(inR), profitable: share,
  mean_win_r: nullable(inR), mean_loss_r: nullable(inR), worst_r: nullable(inR), without_best: shape({removed: count, mean_r: nullable(inR)}),
  unknown_as_loss_r: nullable(inR), break_even_pips: nullable(inR),
  quarters: array(shape({quarter: between(1, 4), smallest_pips: pips, largest_pips: pips, trades: count, known: count, mean_r: nullable(inR)}), 4),
  extra_costs: array(shape({pips: pattern(/^[0-9]{1,3}\.[0-9]$/), mean_r: nullable(inR)}), 20),
};
const parseSide = shape(sideFields);
export type TradeSide = ReturnType<typeof parseSide>;
type Unit = 'days' | 'weeks';
export const differenceFields = {
  difference_r: nullable(inR), difference_ci_low_r: nullable(inR), difference_ci_high_r: nullable(inR), difference_ci_reason: nullable(key),
};
export const checkDifference = (d: {difference_ci_low_r: string | null; difference_ci_high_r: string | null; difference_ci_reason: string | null}) =>
  checkInterval({low: d.difference_ci_low_r, high: d.difference_ci_high_r, reason: d.difference_ci_reason});
/** The setup minus random entries; `units` are the days or the weeks its interval is made of. */
function parseAgainst(value: unknown, unit: Unit, trades: number) {
  const {[unit]: units, ...rest} = object(value);
  const found = shape({pairs: count, random_ends: tally(tradeEnds, count), random_mean_r: nullable(inR), ...differenceFields})(rest);
  checkDifference(found);
  if (found.pairs > trades || (found.pairs === 0) !== (found.difference_r === null) || (found.pairs === 0) !== (found.random_mean_r === null)) fail();
  return {...found, units: count(units)};
}
export type Against = ReturnType<typeof parseAgainst>;
function checkSide(side: TradeSide, trades: number) {
  const {known, ends, quarters, profitable} = side;
  if (tradeEnds.reduce((sum, end) => sum + ends[end], 0) !== trades || known !== trades - ends.unknown || profitable.denominator !== known ||
    profitable.numerator > known || side.doubtful > ends.stop || (side.mean_r === null) !== (known === 0) || side.extra_costs[0]?.mean_r !== side.mean_r ||
    side.extra_costs.some(({mean_r}) => (mean_r === null) !== (known === 0)) || quarters.some((q, i) => i > 0 && q.quarter <= quarters[i - 1].quarter) ||
    quarters.reduce((sum, q) => sum + q.trades, 0) !== trades) fail();
}
const rules = pattern(/^[a-z][a-z0-9.-]{0,127}$/);
const wayOf = shape({
  rules, profile: rules, entries: count, trades: count, no_trade: (v: unknown) => Object.fromEntries(Object.entries(object(v)).map(([name, n]) => [key(name), count(n)])),
  random_per_trade: count, few_random_candles: count, interval_unit: one('days', 'weeks'), pip_points: count, median_stop_pips: nullable(pips),
  nights: shape({trades: count, nights: count}), gross: parseSide as Parser<TradeSide>, net: (v: unknown) => v, net_reason: nullable(key),
});
/** The lower limit of the mean with a few more pips of costs on every trade. */
const reserveOf = shape({pips: pattern(/^[0-9]{1,3}\.[0-9]$/), mean_ci_low_r: nullable(inR)});
/** The trades of a run or of one of its years. Without a spread in the data there is no result after it. */
export function parseTrades(value: unknown) {
  // Runs of the first rules have no reserve and compare every trade with one number of random entries.
  const {years_without_spread: bare, evidence_sha256, random_at_least: least, ...rest} = object(value), all = wayOf(rest), {trades, gross, interval_unit: unit} = all;
  const random_at_least = least === undefined ? all.random_per_trade : count(least);
  let net: (TradeSide & {mean_ci_low_r: string | null; mean_ci_high_r: string | null; mean_ci_reason: string | null; units: number; against: Against; reserve: ReturnType<typeof reserveOf> | null}) | null = null;
  if (all.net !== null) {
    const {against_random, mean_ci_low_r, mean_ci_high_r, mean_ci_reason, [unit]: units, reserve: more, ...side} = object(all.net);
    const mean = shape({mean_ci_low_r: nullable(inR), mean_ci_high_r: nullable(inR), mean_ci_reason: nullable(key)})({mean_ci_low_r, mean_ci_high_r, mean_ci_reason});
    checkInterval({low: mean.mean_ci_low_r, high: mean.mean_ci_high_r, reason: mean.mean_ci_reason});
    const reserve = more === undefined ? null : reserveOf(more);
    if (reserve && (reserve.mean_ci_low_r === null) !== (mean.mean_ci_low_r === null)) fail();
    net = {...parseSide(side), ...mean, units: count(units), against: parseAgainst(against_random, unit, trades), reserve};
    checkSide(net, trades);
  }
  checkSide(gross, trades);
  if ((net === null) !== (all.net_reason !== null) || all.nights.trades > trades || all.few_random_candles > trades || (all.median_stop_pips === null) !== (trades === 0) ||
    Object.values(all.no_trade).reduce((sum, n) => sum + n, trades) !== all.entries) fail();
  const years = bare === undefined ? [] : array(between(1970, 2099), 30)(bare);
  if (years.length && net || random_at_least > all.random_per_trade || net && (least === undefined) !== (net.reserve === null)) fail();
  return {...all, random_at_least, net, evidence_sha256: evidence_sha256 === undefined ? null : hash(evidence_sha256), yearsWithoutSpread: years};
}
export type Trades = ReturnType<typeof parseTrades>;
export type NetTrades = NonNullable<Trades['net']>;
/** What is counted once in one year only, so the years add up to the whole. */
export const tradeSums: ((t: Trades) => number)[] = [t => t.entries, t => t.trades, t => t.few_random_candles, t => t.nights.nights, t => t.nights.trades,
  ...tradeEnds.map(end => (t: Trades) => t.gross.ends[end])];

// ---- entries divided by what a larger timeframe was
const groupStates = ['match', 'other', 'unknown'] as const;
function parseGroup(value: unknown, unit: Unit) {
  const {net, ...rest} = object(value);
  const group = shape({entries: count, trades: count, median_stop_pips: nullable(pips), net_reason: nullable(key)})(rest);
  if (group.trades > group.entries || (net === null) !== (group.net_reason !== null)) fail();
  if (net === null) return {...group, net: null};
  const {against_random, ...told} = object(net);
  return {...group, net: {...shape({known: count, mean_r: nullable(inR)})(told), against: parseAgainst(against_random, unit, group.trades)}};
}
export type TradeGroup = ReturnType<typeof parseGroup>;
/** Every entry is in one group of each division. */
export function parseTradeDivision(value: unknown, whole: Trades) {
  const {groups: asked, match_minus_other} = shape({groups: (v: unknown) => v, match_minus_other: shape(differenceFields)})(value);
  const groups = tally(groupStates, v => parseGroup(v, whole.interval_unit))(asked), rows = groupStates.map(state => groups[state]);
  checkDifference(match_minus_other);
  if (rows.reduce((sum, g) => sum + g.entries, 0) !== whole.entries || rows.reduce((sum, g) => sum + g.trades, 0) !== whole.trades ||
    rows.some(g => (g.net === null) !== (whole.net === null))) fail();
  return {groups, match_minus_other};
}
export type TradeDivision = ReturnType<typeof parseTradeDivision>;

// ---- one row of the history
const overviewFields = shape({trades: count, after_spread: one(true, false), mean_r: nullable(inR), mean_ci_low_r: nullable(inR), mean_ci_high_r: nullable(inR),
  difference_r: nullable(inR), difference_ci_low_r: nullable(inR), difference_ci_high_r: nullable(inR)});
export function parseTradesOverview(value: unknown) {
  const {reserve_ci_low_r: low, ...rest} = object(value), t = {...overviewFields(rest), reserve: low === undefined ? null : {mean_ci_low_r: nullable(inR)(low)}};
  for (const [middle, low, high] of [[t.mean_r, t.mean_ci_low_r, t.mean_ci_high_r], [t.difference_r, t.difference_ci_low_r, t.difference_ci_high_r]])
    if ((low === null) !== (high === null) || low !== null && high !== null && (middle === null || pointUnits(low) > pointUnits(high))) fail();
  if (!t.after_spread && (t.difference_r !== null || t.mean_ci_low_r !== null || t.reserve) || t.reserve && (t.reserve.mean_ci_low_r === null) !== (t.mean_ci_low_r === null)) fail();
  return t;
}
export type TradesOverview = ReturnType<typeof parseTradesOverview>;
