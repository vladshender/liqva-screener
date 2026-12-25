import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from './client';
import compared from './fixtures/hypothesis/comparison.json';
import recorded from './fixtures/hypothesis/recorded.json';
import saved from './fixtures/hypothesis/setups.json';
import final from './fixtures/hypothesis/final.json';
import gbpusd from './fixtures/hypothesis/summary-gbpusd.json';
import several from './fixtures/hypothesis/years.json';
import hundred from './fixtures/hypothesis/hundred.json';
import timeframes from './fixtures/hypothesis/timeframes.json';
import longLife from './fixtures/hypothesis/long-life.json';
import calendar from './fixtures/hypothesis/calendar.json';
import topdown from './fixtures/hypothesis/topdown.json';
import * as api from './hypotheses';

// Every answer below was recorded from the real API on synthetic data; tests change one thing at a time.
const copy = <T>(value: T): T => structuredClone(value);
const setAt = (value: unknown, path: string, next: unknown) => {
  const keys = path.split('.'), last = keys.pop()!;
  const parent = keys.reduce((node, key) => (node as Record<string, unknown>)[key], value) as Record<string, unknown>;
  if (next === undefined) delete parent[last]; else parent[last] = next;
};
const changed = <T>(value: T, ...changes: [string, unknown][]): T => {
  const result = copy(value);
  for (const [path, next] of changes) setAt(result, path, next);
  return result;
};
const setups = api.parseSetups(saved.setups), [fvg, sweep] = setups;
const {parameters: _, ...bare} = recorded.body;
const body = api.hypothesisBody({...bare, parameters: {rejection_bars: 12, target_bars: 96, swing_left: 2, swing_right: 2, wick_numerator: 1, wick_denominator: 2}});
const wire = (data: unknown) => ({...recorded.emptyHistory.json, data});
const us = (date: string) => BigInt(Date.parse(date + 'T00:00:00Z')) * 1000n;

describe('catalogue of setups', () => {
  it('reads both recorded setups', () => {
    expect(setups.map(s => s.id)).toEqual([api.FIRST_SETUP, 'swing-sweep-reclaim-v1']);
    expect(fvg.parameters.filter(api.byTimeframe).map(p => p.name)).toEqual(['return_bars']);
    expect(sweep.parameters.filter(api.byTimeframe).map(p => p.name)).toEqual(['reclaim_bars']);
    expect(fvg.parameters.map(p => api.denominatorOf(fvg, p)?.name).filter(Boolean)).toEqual(['wick_denominator']);
  });
  it.each<[string, string, unknown]>([
    ['no setups', 'data.setups', []], ['a repeated setup', 'data.setups.1.id', api.FIRST_SETUP], ['an id without a version', 'data.setups.1.id', 'sweep'],
    ['an unknown field', 'data.setups.0.color', 'red'], ['a nameless setup', 'data.setups.0.name', ' '], ['a repeated step', 'data.setups.0.steps.1.state', 'await_return'],
    ['a step named as an end', 'data.setups.0.steps.0.state', 'expired'], ['another order of the last steps', 'data.setups.0.steps.3.state', 'confirmed'],
    ['no first step', 'data.setups.0.steps', fvg.steps.slice(-3)], ['a repeated parameter', 'data.setups.0.parameters.1.name', 'return_bars'],
    ['a usual value above the limit', 'data.setups.0.parameters.0.default.3600.300', 20001], ['a usual value below the limit', 'data.setups.0.parameters.0.minimum', 49],
    ['a missing pair', 'data.setups.0.parameters.0.default.900.60', undefined], ['no pairs', 'data.setups.0.parameters.0.default', {}],
    ['an unknown timeframe', 'data.setups.0.parameters.0.default.86400', {300: 1}], ['one value for every entry', 'data.setups.0.parameters.0.default.300', 48], ['another type', 'data.setups.0.parameters.0.type', 'decimal'],
  ])('rejects %s', (_name, path, value) => {
    expect(() => api.parseSetups(changed(saved.setups, [path, value]))).toThrow('invalid_response');
  });
});

describe('hypothesis request', () => {
  it('keeps the exact values and leaves return_bars out until it is chosen', () => {
    expect(api.hypothesisBody(body)).toEqual(body);
    expect('return_bars' in body.parameters).toBe(false);
    expect(api.hypothesisBody(changed(body, ['parameters.return_bars', 100])).parameters.return_bars).toBe(100);
  });
  it('writes equal requests identically whatever the field order', () => {
    const reversed = Object.fromEntries(Object.entries({...body, parameters: Object.fromEntries(Object.entries(body.parameters).reverse())}).reverse());
    expect(JSON.stringify(api.hypothesisBody(reversed))).toBe(JSON.stringify(body));
  });
  it('checks the structure only: the limits belong to the catalogue, which may not have arrived yet', () => {
    const other = changed(body, ['setup', 'some-other-v2'], ['parameters', {b_bars: 5000, a_bars: 0}]);
    expect(JSON.stringify(api.hypothesisBody(other).parameters)).toBe('{"a_bars":0,"b_bars":5000}');
    expect(api.hypothesisBody(other).setup).toBe('some-other-v2');
    expect(body).not.toHaveProperty('setup');
  });
  it.each<[string, unknown]>([
    ['parameters.return_bars', null], ['parameters.rejection_bars', '12'], ['parameters.target_bars', 1.5], ['parameters.Swing', 1], ['parameters', []],
    ['setup', null], ['setup', 'Sweep'], ['setup', 'sweep'], ['extra', 1], ['observation_tf_s', 120], ['observation_tf_s', 14400], ['zone_tf_s', 43200], ['zone_tf_s', '3600'], ['direction', 'up'],
    ['end_us', body.start_us], ['start_us', '1741579500000000'], ['series_family', 'binance'], ['manifest_sha256', 'x'],
  ])('rejects %s = %j', (path, value) => {
    expect(() => api.hypothesisBody(changed(body, [path, value]))).toThrow();
  });
  it('allows one calendar year from the UTC start date, 29 February to 28 February', () => {
    for (const [start, end] of [['2025-01-01', '2026-01-01'], ['2023-03-01', '2024-03-01'], ['2024-02-29', '2025-02-28'], ['2024-01-01', '2025-01-01']]) {
      expect(api.yearEnd(us(start))).toBe(us(end));
      const year = changed(body, ['start_us', String(us(start))], ['end_us', String(us(end))]);
      expect(() => api.hypothesisBody(year)).not.toThrow();
      expect(() => api.hypothesisBody(changed(year, ['end_us', String(us(end) + 3_600_000_000n)]))).toThrow();
    }
  });
});

describe('hypothesis run', () => {
  it.each([['started', 'running', 'running'], ['reading', 'running', 'reading'], ['readingHour', 'running', 'reading'], ['evaluating', 'running', 'evaluating'],
    ['writing', 'running', 'writing'], ['cancelRequested', 'cancel_requested', 'cancel_requested'], ['cancelled', 'cancelled', 'cancelled'],
    ['failed', 'failed', 'failed'], ['timeout', 'failed', 'failed'], ['interrupted', 'interrupted', 'interrupted'], ['job_succeeded', 'succeeded', 'succeeded'],
    ['lateCancel', 'succeeded', 'succeeded']] as const)('reads %s', (name, state, stage) => {
    const job = api.parseHypothesisJob(recorded[name].json);
    expect([job.state, job.stage]).toEqual([state, stage]);
    expect(api.finished(job)).toBe(!['running', 'cancel_requested'].includes(state));
    expect(job.run_id).toBe(state === 'succeeded' ? job.job_id : null);
    expect(() => api.parseHypothesisJob(recorded[name].json, '10000000-0000-4000-8000-000000000000')).toThrow();
  });
  it.each<['reading' | 'failed' | 'job_succeeded', string, unknown]>([
    ['reading', 'data.stage', 'writing'], ['reading', 'data.progress.timeframe_s', 120], ['reading', 'data.run_id', recorded.reading.json.data.job_id],
    ['reading', 'data.error_code', 'x'], ['failed', 'data.error_code', null], ['failed', 'data.progress', recorded.reading.json.data.progress],
    ['job_succeeded', 'data.run_id', null], ['job_succeeded', 'data.run_id', recorded.failed.json.data.job_id], ['job_succeeded', 'data.updated_us', '1'],
  ])('rejects %s with %s = %j', (name, path, value) => {
    expect(() => api.parseHypothesisJob(changed(recorded[name].json, [path, value]))).toThrow();
  });
});

describe('hypothesis result', () => {
  const detail = recorded.detail_succeeded.json;
  it('reads a recorded result and an empty one', () => {
    const value = api.parseHypothesisDetail(detail, setups);
    expect(value.source.profile.symbol).toBe('EURUSD');
    expect(value.request.parameters.return_bars).toBeNull();
    expect(value.spec.parameters.return_bars).toBe(288);
    expect(value.setup.id).toBe(api.FIRST_SETUP);
    expect(value.summary.candidates).toBe(1);
    expect(api.parseHypothesisDetail(recorded.detail_empty.json, setups).summary.candidates).toBe(0);
    expect(api.hypothesisSummary(gbpusd, fvg).terminal.reached).toBe(567);
  });
  it.each<[string, [string, unknown][]]>([
    ['terminal states that do not add up', [['terminal.expired', 1992], ['reached_state.expired', 1992], ['terminal_share.expired.numerator', 1992], ['reached_share.expired.numerator', 1992]]],
    ['a step above the previous one', [['reached_state.confirmed', 5550], ['reached_share.confirmed.numerator', 5550]]],
    ['targets above confirmed zones', [['reached_state.tracking', 1255], ['reached_share.tracking.numerator', 1255]]],
    ['more reached than determined', [['reached_state.tracking', 566], ['reached_share.tracking.numerator', 566]]],
    ['a first step that is not every zone', [['reached_state.await_return', 8199], ['reached_share.await_return.numerator', 8199]]],
    ['reached that differs from its terminal state', [['reached_state.reached', 566], ['reached_share.reached.numerator', 566]]],
    ['observations that differ from reached', [['bars_to_target.observations', 566]]],
    ['a reached share of other zones', [['reached_share.reached.denominator', 1203]]],
    ['a terminal share of other zones', [['terminal_share.reached.denominator', 1203]]],
    ['a share that is not its count', [['terminal_share.reached.numerator', 568]]],
    ['a zero quartile', [['bars_to_target.p25', '0']]],
    ['quartiles out of order', [['bars_to_target.p25', '3.25']]],
    ['a median above the third quartile', [['bars_to_target.median', '10']]],
    ['a missing quartile', [['bars_to_target.median', null]]],
    ['a numeric quartile', [['bars_to_target.median', 3]]],
    ['a missing state', [['terminal.ambiguous', undefined]]],
    ['an unknown state', [['terminal.lost', 0]]],
    ['a negative count', [['reached_state.unknown', -1]]],
    ['censored phases that do not add up', [['censored_phase.tracking', 1]]],
  ])('shows no numbers for %s', (_name, changes) => {
    expect(() => api.hypothesisSummary(changed(gbpusd, ...changes), fvg)).toThrow('invalid_response');
  });
  it('needs three nulls when nothing reached the target', () => {
    expect(() => api.hypothesisSummary(changed(recorded.detail_empty.json.data.summary, ['bars_to_target.p25', '1']), fvg)).toThrow();
  });
  it.each<[string, unknown]>([
    ['data.spec.return_bars', 48], ['data.spec.direction', 'short'], ['data.spec.wick_numerator', 0], ['data.censored', []],
    ['data.source.dataset.revision_id', '10000000-0000-4000-8000-000000000000'], ['data.format', 'fx-hypothesis-v2'], ['data.events_sha256', 'x'],
  ])('rejects a result with %s = %j', (path, value) => {
    expect(() => api.parseHypothesisDetail(changed(detail, [path, value]), setups)).toThrow('invalid_response');
  });
  it.each<[string, unknown]>([
    ['dataset.series_id', 's2_' + '0'.repeat(64)], ['dataset.manifest_sha256', '0'.repeat(64)], ['dataset.identity_json', '{}'], ['extra', 1],
    ['grids', []], ['grids.0.usable_bars', 1], ['grids.0.usable_bars', 1e6], ['grids.1', undefined],
  ])('rejects input evidence with %s = %j', (path, value) => {
    expect(() => api.parseHypothesisDetail(changed(detail, ['data.source.' + path, value]), setups)).toThrow();
  });
  it('never lets the first setup have the end of another one', () => {
    const joined = {'terminal.merged': 0, 'reached_state.merged': 0, 'terminal_share.merged': {numerator: 0, denominator: 1}, 'reached_share.merged': {numerator: 0, denominator: 1}};
    const value = changed(detail, ...Object.entries(joined).map(([path, next]): [string, unknown] => ['data.summary.' + path, next]));
    expect(() => api.parseHypothesisDetail(value, setups)).toThrow('invalid_response');
  });
});

describe('result of the second setup', () => {
  const few = saved.few_days, {summary} = saved.sweep.data;
  it('is read with its own steps, ends and parameters', () => {
    const value = api.parseHypothesisDetail(saved.sweep, setups);
    expect(value.setup).toBe(sweep);
    expect(value.summary.terminal.merged).toBe(summary.terminal.merged);
    expect(value.spec.parameters).toEqual({sweep_bars: 288, reclaim_bars: 3, target_bars: 96, swing_left: 2, swing_right: 2});
    expect(value.comparison?.entries).toBe(value.summary.reached_state.tracking);
    expect(api.parseHypothesisDetail(few, setups).spec.parameters.reclaim_bars).toBe(5);
    expect(api.parseHypothesisDetail(few, setups).censored[0].candidate).toMatch(/^hypothesis-level_/);
  });
  it.each<[string, [string, unknown][]]>([
    ['another version', [['spec.version', api.FIRST_SETUP]]], ['a missing version', [['spec.version', undefined]]],
    ['a request parameter that was not used', [['request.parameters.sweep_bars', 200]]], ['a used parameter that was not asked for', [['spec.reclaim_bars', 4]]],
    ['a usual value of the other timeframe', [['spec.reclaim_bars', 12]]], ['a parameter above its limit', [['request.parameters.reclaim_bars', 20001], ['spec.reclaim_bars', 20001]]],
    ['a parameter below its limit', [['request.parameters.sweep_bars', 0], ['spec.sweep_bars', 0]]], ['null where the usual value is one', [['request.parameters.sweep_bars', null]]],
    ['a parameter of the first setup', [['request.parameters.return_bars', 48]]], ['a missing parameter', [['request.parameters.reclaim_bars', undefined]]],
    ['a missing parameter of the spec', [['spec.sweep_bars', undefined]]], ['an undeclared number', [['spec.depth', 5]]], ['an undeclared object', [['spec.depth', {}]]],
    ['a changed shared rule', [['spec.target_rule', 'other-v1']]], ['a missing shared rule', [['spec.swing_rule', undefined]]],
    ['joined entries that are not counted', [['summary.terminal.merged', summary.terminal.merged - 1]]],
    ['joined entries in one place only', [['summary.terminal.merged', undefined]]],
    ['joined entries without a share', [['summary.terminal_share.merged', undefined]]],
    ['a step of the first setup', [['summary.reached_state.await_return', 0]]],
    ['a missing step', [['summary.reached_state.await_sweep', undefined]]],
    ['a step above the previous one', [['summary.reached_state.await_reclaim', 1e6], ['summary.reached_share.await_reclaim.numerator', 1e6]]],
    ['a comparison of other entries', [['comparison.entries', saved.sweep.data.comparison.entries + 1], ['comparison.excluded.no_stop_distance', 1]]],
  ])('shows no numbers for %s', (_name, changes) => {
    expect(() => api.parseHypothesisDetail(changed(saved.sweep, ...changes.map(([path, next]): [string, unknown] => ['data.' + path, next])), setups)).toThrow('invalid_response');
  });
  it('accepts plain words and switches the setup declares for itself', () => {
    expect(() => api.parseHypothesisDetail(changed(saved.sweep, ['data.spec.level_rule', 'any-v1'], ['data.spec.strict', false]), setups)).not.toThrow();
  });
  it.each([['phase', 'await_return'], ['candidate', 'level_' + '0'.repeat(64)], ['candidate', 'hypothesis-level_x']])('rejects a pending case with %s = %s', (name, next) => {
    expect(() => api.parseHypothesisDetail(changed(few, ['data.censored.0.' + name, next]), setups)).toThrow('invalid_response');
  });
  it('is not guessed without its description', () => {
    expect(() => api.parseHypothesisDetail(saved.sweep, [fvg])).toThrow(api.UnknownSetup);
  });
});

describe('a run on other timeframes', () => {
  const {detail, history} = timeframes;
  it('is read with the usual values of its own pair', () => {
    const value = api.parseHypothesisDetail(detail, setups);
    expect([value.request.zone_tf_s, value.request.observation_tf_s, value.source.grids.map(g => g.timeframe_s)]).toEqual([14400, 900, [900, 14400]]);
    expect(value.request.parameters).toEqual({sweep_bars: 384, reclaim_bars: null, target_bars: 96, swing_left: 2, swing_right: 2});
    expect(value.spec.parameters).toEqual({sweep_bars: 384, reclaim_bars: 16, target_bars: 96, swing_left: 2, swing_right: 2});
    expect(api.parseHypothesisHistory(history, setups, null).runs[0].overview).toMatchObject({zone_tf_s: 14400, observation_tf_s: 900});
  });
  it.each<[string, unknown]>([['data.spec.observation_tf_s', 300], ['data.request.observation_tf_s', 300], ['data.spec.reclaim_bars', 48], ['data.source.grids.1.timeframe_s', 3600]])(
    'rejects %s = %j', (path, next) => expect(() => api.parseHypothesisDetail(changed(detail, [path, next]), setups)).toThrow('invalid_response'));
  it('starts and ends on whole entry candles, from one hour on whole hours', () => {
    const at = (zone: number, entry: number, minutes: number) => () => api.hypothesisBody(changed(body, ['zone_tf_s', zone], ['observation_tf_s', entry],
      ['start_us', String(us('2025-02-03') + BigInt(minutes) * 60_000_000n)], ['end_us', String(us('2025-02-05'))]));
    for (const [zone, entry, minutes] of [[60, 60, 1], [900, 60, 1], [900, 300, 5], [900, 900, 15], [3600, 60, 60], [28800, 3600, 60]]) expect(at(zone, entry, minutes)).not.toThrow();
    for (const [zone, entry, minutes] of [[900, 300, 1], [900, 900, 5], [3600, 60, 1], [14400, 900, 15]]) expect(at(zone, entry, minutes)).toThrow();
  });
});

/** A setup that exists only in this answer: nothing on the client may know it by name. */
export const third: api.Setup = {...sweep, id: 'range-break-v3', name: 'Вихід з діапазону',
  steps: [{state: 'await_break', name: 'Діапазон', note: 'Ціна стоїть'}, ...sweep.steps.slice(-3)],
  parameters: [{...sweep.parameters[0], name: 'break_bars', label: 'Чекати виходу', default: {300: {300: 10}, 3600: {300: 20}}}, ...sweep.parameters.slice(-3).map(p => ({...p, default: {300: {300: p.default[300]![300]!}, 3600: {300: p.default[3600]![300]!}}}))]};
describe('a setup added on the server only', () => {
  const share = (counts: Record<string, number>) => Object.fromEntries(Object.entries(counts).map(([state, numerator]) => [state, {numerator, denominator: 9}]));
  const terminal = {reached: 2, invalidated: 3, ambiguous: 0, expired: 4, no_target: 0, market_closed: 0, unknown: 0, censored: 0};
  const reached_state = {await_break: 9, confirmed: 5, tracking: 5, ...terminal};
  const {sweep_bars: _s, reclaim_bars: _r, ...spec} = saved.sweep.data.spec, {data} = saved.sweep, rules = {target_bars: 96, swing_left: 2, swing_right: 2};
  const {comparison: _c, ...old} = data;
  const detail = {...saved.sweep, data: {...old, event_count: 30, request: {...data.request, setup: third.id, parameters: {break_bars: null, ...rules}},
    spec: {...spec, version: third.id, break_bars: 10, box: 'closed'}, summary: {...data.summary, candidates: 9, terminal, reached_state,
      terminal_share: share(terminal), reached_share: share(reached_state), censored_phase: {await_break: 0, tracking: 0},
      bars_to_target: {observations: 2, p25: '1', median: '2', p75: '3'}}}};
  it('has its result and its history row read by the catalogue alone', () => {
    const value = api.parseHypothesisDetail(detail, [...setups, third]);
    expect([value.setup.name, value.spec.parameters.break_bars, value.summary.reached_state.await_break]).toEqual([third.name, 10, 9]);
    const row = {...saved.history.data.runs[0], setup: third.id, parameters: {break_bars: 12, ...rules}};
    const page = (known: api.Setup[]) => api.parseHypothesisHistory({...saved.history, data: {runs: [row], next_after: null}}, known, null).runs[0];
    expect(page([...setups, third]).overview?.setup).toBe(third);
    expect(page(setups)).toMatchObject({overview: null, unknown: third.id});
  });
});

describe('comparison with random candles', () => {
  const value = compared.interval.data.comparison;
  it('is read from new results and absent from older ones', () => {
    const detail = api.parseHypothesisDetail(compared.interval, setups);
    expect(detail.comparison?.difference_pp).toBe(value.difference_pp);
    expect(detail.comparison?.entries).toBe(detail.summary.reached_state.tracking);
    expect(api.parseHypothesisDetail(recorded.detail_succeeded.json, setups).comparison).toBeNull();
    expect(api.hypothesisComparison(compared.empty).difference_ci_reason).toBe('insufficient_days');
  });
  it.each<[string, [string, unknown][]]>([
    ['entries that do not add up', [['excluded.no_stop_distance', value.excluded.no_stop_distance + 1]]],
    ['outcomes that do not add up', [['random.terminal.expired', value.random.terminal.expired + 1]]],
    ['a share of other entries', [['setup.reached_share.denominator', value.compared + 1]]],
    ['a share that is not its count', [['setup.reached_share.numerator', value.setup.terminal.reached + 1]]],
    ['half an interval', [['difference_ci_low_pp', null]]],
    ['an interval with a reason', [['difference_ci_reason', 'insufficient_days']]],
    ['no interval and no reason', [['difference_ci_low_pp', null], ['difference_ci_high_pp', null]]],
    ['a reversed interval', [['difference_ci_low_pp', value.difference_ci_high_pp], ['difference_ci_high_pp', value.difference_ci_low_pp]]],
    ['a missing difference', [['difference_pp', null]]],
    ['a numeric difference', [['difference_pp', 1.5]]],
    ['another profile', [['profile', 'other-v1']]],
    ['an unknown field', [['score', 1]]],
  ])('rejects %s', (_name, changes) => {
    expect(() => api.hypothesisComparison(changed(value, ...changes))).toThrow('invalid_response');
  });
  it('must cover every entry of the summary', () => {
    const detail = changed(compared.interval, ['data.comparison', compared.empty]);
    expect(() => api.parseHypothesisDetail(detail, setups)).toThrow('invalid_response');
  });
});

describe('comparison with a hundred random candles', () => {
  const first = 'same-hour-20-paired-day-bootstrap-2000-p2.5-p97.5-min30-v1', second = 'same-hour-100-paired-day-bootstrap-2000-p2.5-p97.5-min30-v2';
  const year = api.parseHypothesisDetail(hundred.year, setups), years = api.parseHypothesisDetail(hundred.years, setups);
  it('is read next to the runs saved with twenty', () => {
    expect(year.comparison).toEqual(hundred.year.data.comparison);
    expect(year.comparison).toMatchObject({profile: second, random_per_entry: 100});
    expect(year.comparison?.random.reached_share.denominator).toBe(100 * year.comparison!.compared);
    expect(api.parseHypothesisDetail(compared.interval, setups).comparison).toMatchObject({profile: first, random_per_entry: 20});
    expect(api.parseHypothesisDetail(several.twenty, setups).comparison).toMatchObject({profile: first, random_per_entry: 20});
  });
  it('gives a year the same numbers alone and among others', () => {
    const {summary, comparison} = years.years!.find(row => row.year === 2024)!;
    expect({summary, comparison}).toEqual({summary: year.summary, comparison: year.comparison});
  });
  it('accepts only the two pairs of a profile and its number of candles', () => {
    // Nothing was compared here, so the pair is the only thing that can be wrong.
    const pair = (profile: string, each: number) => () => api.hypothesisComparison(changed(compared.empty, ['profile', profile], ['random_per_entry', each]));
    expect(pair(first, 20)).not.toThrow();
    expect(pair(second, 100)).not.toThrow();
    for (const [profile, each] of [[first, 100], [second, 20], [second, 50], ['other-v2', 100]] as const) expect(pair(profile, each)).toThrow('invalid_response');
  });
  it('never mixes profiles in one run on several years', () => {
    const scaled = (value: typeof several.twenty.data.comparison) => ({...value, profile: second, random_per_entry: 100, random: {
      terminal: Object.fromEntries(Object.entries(value.random.terminal).map(([key, n]) => [key, 5 * n])),
      reached_share: {numerator: 5 * value.random.reached_share.numerator, denominator: 5 * value.random.reached_share.denominator}}});
    const {data} = several.twenty, total: [string, unknown] = ['data.comparison', scaled(data.comparison)];
    const rows = data.years.map((row, i): [string, unknown] => [`data.years.${i}.comparison`, scaled(row.comparison)]);
    expect(() => api.parseHypothesisDetail(changed(several.twenty, total, ...rows), setups)).not.toThrow();
    expect(() => api.parseHypothesisDetail(changed(several.twenty, total, ...rows.slice(1)), setups)).toThrow('invalid_response');
    expect(() => api.parseHypothesisDetail(changed(several.twenty, ...rows), setups)).toThrow('invalid_response');
  });
  it('keeps old and new runs in one history', () => {
    const page = api.parseHypothesisHistory(hundred.history, setups, null);
    expect(page.runs).toHaveLength(5);
    expect(page.runs.every(row => row.overview?.comparison)).toBe(true);
  });
});

describe('final check and attempts', () => {
  const origin = final.available.data.request.final_of, run = final.exists.data.run_id;
  it('reads why a check is unavailable, or the exact request for it', () => {
    expect(api.parseFinalCheck(final.incomplete, origin)).toMatchObject({reason: 'final_data_incomplete', run_id: null, request: null});
    expect(api.parseFinalCheck(final.exists, origin)).toMatchObject({reason: 'final_exists', run_id: run, request: null});
    const {request} = api.parseFinalCheck(final.available, origin), {reclaim_bars, ...parameters} = final.available.data.request.parameters;
    expect(reclaim_bars).toBeNull();
    expect(request).toEqual({...final.available.data.request, parameters});
    expect(api.hypothesisBody(request)).toEqual(request);
  });
  it.each<[string, unknown]>([['holdout', 'fx-holdout-2027-v1'], ['reason', 'final_exists'], ['run_id', run], ['request', null], ['request.final_of', run], ['request.final_of', undefined],
    ['request.end_us', '1798761600000000'], ['request.start_us', '1767225900000000'], ['extra', 1]])('refuses an answer with a wrong %s', (path, value) => {
    expect(() => api.parseFinalCheck(changed(final.available, ['data.' + path, value]), origin)).toThrow();
  });
  it('knows the first run and the place of a final result', () => {
    expect(api.parseHypothesisDetail(final.final, setups).final).toEqual({origin, rank: 1});
    expect(api.parseHypothesisDetail(final.origin, setups).final).toBeNull();
    for (const [path, value] of [['final_rank', undefined], ['final_rank', 0], ['request.final_of', undefined], ['request.end_us', '1798750800000000']] as const) {
      expect(() => api.parseHypothesisDetail(changed(final.final, ['data.' + path, value]), setups)).toThrow();
    }
    expect(() => api.parseHypothesisDetail(changed(final.origin, ['data.final_rank', 1]), setups)).toThrow();
  });
  it('marks final checks in the history', () => {
    expect(api.parseHypothesisHistory(final.history, setups, null).runs.map(row => row.overview?.final)).toEqual([true, false]);
    expect(() => api.parseHypothesisHistory(changed(final.history, ['data.runs.1.final_of', run]), setups, null)).toThrow();
  });
  it('counts attempts only when the numbers add up', () => {
    const {setups: each, total} = api.parseTrials(final.trials);
    expect(each.map(s => [s.setup, s.checks, s.finals])).toEqual([[api.FIRST_SETUP, 0, 0], ['swing-sweep-reclaim-v1', 1, 1]]);
    expect(total).toMatchObject({variants: 1, checks: 1, includes_zero: 1, finals: 1, unreadable: 0});
    for (const path of ['total.checks', 'total.finals', 'total.above_zero', 'setups.1.variants', 'setups.0.no_interval', 'total.unreadable']) {
      expect(() => api.parseTrials(changed(final.trials, ['data.' + path, path.endsWith('unreadable') ? -1 : 5]))).toThrow();
    }
  });
});

describe('hypothesis history', () => {
  // Rows recorded before the server knew about comparisons get the field it now sends for them.
  const older = {...recorded.history.json, data: {...recorded.history.json.data, runs: recorded.history.json.data.runs.map(row => ({...row, comparison: null}))}};
  it('separates a damaged row from complete ones', () => {
    const page = api.parseHypothesisHistory(older, setups, null);
    expect(page.runs.map(row => row.overview?.candidates ?? null)).toEqual([null, 0, 1]);
    expect(page.runs.map(row => row.overview?.reached ?? null)).toEqual([null, 0, 0]);
    expect(page.runs[2].overview?.parameters).toEqual(recorded.detail_succeeded.json.data.request.parameters);
    expect(api.parseHypothesisHistory(changed(recorded.page.json, ['data.runs.0.comparison', null]), setups, null, 1).next_after).toBe(page.runs[0].id);
    expect(api.parseHypothesisHistory(recorded.emptyHistory.json, setups, null).runs).toEqual([]);
  });
  const rows = older.data.runs;
  it.each<[string, unknown[], string | null]>([
    ['a partly empty row', [{...rows[1], candidates: null}], null], ['a row with one value', [{...rows[0], symbol: 'EURUSD'}], null],
    ['a wrong order', [rows[1], rows[0]], null], ['a repeated row', [rows[1], rows[1]], null], ['the cursor row again', [rows[1]], rows[1].id],
    ['a reversed period', [{...rows[1], end_us: rows[1].start_us}], null],
    ['more reached than zones', [{...rows[2], reached: 2}], null], ['a row without parameters', [{...rows[2], parameters: null}], null],
    ['a row without reached', [Object.fromEntries(Object.entries(rows[2]).filter(([key]) => key !== 'reached'))], null],
    ['an unknown parameter', [{...rows[2], parameters: {...rows[2].parameters, extra: 1}}], null],
    ['a missing return_bars', [{...rows[2], parameters: {...rows[2].parameters, return_bars: undefined}}], null],
    ['a shadow above the whole candle', [{...rows[2], parameters: {...rows[2].parameters, wick_numerator: 3}}], null],
    ['a row without a comparison field', [{...rows[2], comparison: undefined}], null],
    ['a damaged row with parameters left', [{...rows[0], parameters: rows[2].parameters}], null],
  ])('rejects %s', (_name, runs, after) => {
    expect(() => api.parseHypothesisHistory(wire({runs, next_after: null}), setups, after)).toThrow();
  });
  it('shows the runs of both setups with their comparison', () => {
    const page = api.parseHypothesisHistory(saved.history, setups, null);
    expect(page.runs.map(row => row.overview?.setup.id)).toEqual([sweep.id, fvg.id, sweep.id]);
    const {compared, difference_pp} = saved.sweep.data.comparison;
    expect(page.runs[2].overview?.comparison).toMatchObject({compared, difference_pp});
    expect(page.runs[0].overview?.comparison?.difference_ci_low_pp).toBeNull();
  });
  it.each<[string, Record<string, unknown>]>([
    ['half an interval', {difference_ci_low_pp: null}], ['a reversed interval', {difference_ci_low_pp: '99.000000000000'}], ['no difference', {difference_pp: null}],
    ['numbers without entries', {compared: 0}], ['more entries than cases', {compared: 1e6}], ['a missing field', {compared: undefined}], ['an unknown field', {days: 40}],
  ])('rejects a comparison with %s', (_name, next) => {
    const row = saved.history.data.runs[2];
    expect(() => api.parseHypothesisHistory(wire({runs: [{...row, comparison: {...row.comparison, ...next}}], next_after: null}), setups, null)).toThrow('invalid_response');
  });
  it('keeps the row of an unknown setup without failing the page', () => {
    const other = {...rows[1], setup: 'old-idea-v1', parameters: {anything: 1}};
    const page = api.parseHypothesisHistory(wire({runs: [rows[0], other], next_after: other.id}), setups, null, 2);
    expect(page.runs.map(row => [row.overview, row.unknown])).toEqual([[null, null], [null, 'old-idea-v1']]);
    expect(page.next_after).toBe(other.id);
    expect(() => api.parseHypothesisHistory(wire({runs: [other, rows[0]], next_after: null}), setups, null)).toThrow();
    expect(() => api.parseHypothesisHistory(wire({runs: [{...other, setup: 'Sweep'}], next_after: null}), setups, null)).toThrow();
  });
  it('rejects a cursor that is not the last row of a full page', () => {
    expect(() => api.parseHypothesisHistory(wire({runs: rows, next_after: rows[2].id}), setups, null)).toThrow();
    expect(() => api.parseHypothesisHistory(wire({runs: rows, next_after: rows[0].id}), setups, null, 3)).toThrow();
  });
});

describe('hypothesis launch answers', () => {
  afterEach(() => vi.unstubAllGlobals());
  const respond = (answer: {status: number; json: unknown}) => {
    const fetch = vi.fn(async (_url: string, _init: RequestInit) => Response.json(answer.json, {status: answer.status}));
    vi.stubGlobal('fetch', fetch); vi.stubGlobal('sessionStorage', {getItem: () => null, setItem: () => undefined});
    return fetch;
  };
  const failure = async (answer: {status: number; json: unknown}) => {
    respond(answer);
    try { await api.hypothesisStart(body, '10000000-0000-4000-8000-000000000001'); } catch (error) { return error; }
    throw Error('expected a failure');
  };
  const refusal = (code: string, status = 409) => ({status, json: {error: {...recorded.busy.json.error, code}}});
  it('sends the exact body with the idempotency key', async () => {
    const fetch = respond(recorded.started);
    await api.hypothesisStart(body, '10000000-0000-4000-8000-000000000001');
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe('/api/v2/research/hypotheses/jobs');
    expect(init.body).toBe(JSON.stringify(body));
    expect(new Headers(init.headers).get('Idempotency-Key')).toBe('10000000-0000-4000-8000-000000000001');
  });
  it.each(['job_busy', 'study_job_limit', 'disk_capacity', 'disk_free_floor', 'study_unavailable', 'fx_study_insufficient_coverage',
    'reserved_period', 'final_origin_unavailable', 'final_mismatch', 'final_no_interval', 'final_exists', 'final_data_incomplete'])('%s means nothing was created', async code => {
    expect(api.launchFailure(await failure(refusal(code)))).toBe('rejected');
    expect(api.launchFailure(await failure(refusal(code, 503)))).toBe('unknown');
  });
  it('never treats an unclear answer as a refusal', async () => {
    expect(api.launchFailure(await failure(recorded.invalid))).toBe('rejected');
    expect(api.launchFailure(await failure(refusal('idempotency_conflict')))).toBe('conflict');
    for (const answer of [refusal('internal_error', 500), refusal('something_new'), refusal('session_required', 401), refusal('rate_limited', 429),
      {status: 202, json: {}}, {status: 202, json: 'broken'}]) expect(api.launchFailure(await failure(answer))).toBe('unknown');
    expect(api.launchFailure(new TypeError('network'))).toBe('unknown');
    expect(api.launchFailure(new DOMException('late', 'TimeoutError'))).toBe('unknown');
  });
  it('keeps the server sentence only for insufficient coverage', async () => {
    const coverage = await failure(recorded.startCoverage) as ApiError, busy = await failure(recorded.startBusy) as ApiError;
    expect(coverage.note).toBe('Недостатньо повних даних за період (14% з потрібних 90%)');
    expect(busy.note).toBeNull();
  });
  it('knows which check already exists', async () => {
    expect((await failure(final.refused) as ApiError).runId).toBe(final.exists.data.run_id);
    expect((await failure(changed(final.refused, ['json.error.details', [{run_id: '../x'}]])) as ApiError).runId).toBeNull();
    expect((await failure(refusal('final_exists')) as ApiError).runId).toBeNull();
  });
});

describe('a run on several years', () => {
  const {request} = several.twenty.data, all = Array.from({length: 20}, (_, i) => 2006 + i);
  const {parameters: _p, years: _y, ...rest} = request, multi = {...rest, parameters: {target_bars: 96}};
  const edges = (first: number, last: number) => ({start_us: String(api.yearRange(first).start), end_us: String(api.yearRange(last).end)});
  it('ends a year where the server does, leap years included', () => {
    expect(api.yearRange(2024)).toEqual({start: us('2024-01-01'), end: us('2025-01-01') - 7_200_000_000n});
    expect(edges(2006, 2025)).toEqual({start_us: request.start_us, end_us: request.end_us});
  });
  it('is asked for with the exact list, and one period is asked for without it', () => {
    const value = api.hypothesisBody({...multi, years: all});
    expect(value.years).toEqual(all);
    expect(api.hypothesisBody({...multi, ...edges(2019, 2024), years: [2019, 2021, 2024]}).years).toEqual([2019, 2021, 2024]);
    expect(api.hypothesisBody({...multi, ...edges(2024, 2024)})).not.toHaveProperty('years');
    expect(api.hypothesisBody({...multi, ...edges(1990, 2019), years: Array.from({length: 30}, (_, i) => 1990 + i)}).years).toHaveLength(30);
  });
  it.each<[string, Record<string, unknown>]>([
    ['no years', {years: []}], ['a repeated year', {years: [2006, 2006, 2025]}], ['another order', {years: [2006, 2010, 2009, 2025]}], ['text', {years: ['2006', '2025']}],
    ['a fraction', {years: [2006, 2010.5, 2025]}], ['null', {years: null}], ['a later start', {years: [2007, 2025]}], ['an earlier end', {years: [2006, 2024]}],
    ['31 years', {...edges(1990, 2020), years: Array.from({length: 31}, (_, i) => 1990 + i)}], ['a year before 1970', {start_us: '0', end_us: edges(1970, 1970).end_us, years: [1969, 1970]}],
    ['a final check', {...edges(2026, 2026), years: [2026], final_of: several.succeeded.data.job_id}], ['nothing at all', {}],
  ])('rejects %s', (_name, changes) => expect(() => api.hypothesisBody({...multi, ...changes})).toThrow());

  it('lists the years of each series', () => {
    const [series] = api.parseYears(several.listed);
    expect(series.years.filter(y => y.whole && !y.reserved).map(y => y.year)).toEqual(all);
    expect(series.years.filter(y => !y.whole).map(y => y.year)).toEqual([2005, 2026]);
    expect(series.years.filter(y => y.reserved).map(y => y.year)).toEqual([2026]);
  });
  it.each<[string, unknown]>([['0.years.0.year', 2006], ['0.years.0.year', '2005'], ['0.years.0.reserved', true], ['0.years.21.reserved', false], ['0.years.0.whole', null],
    ['0.revision_id', 'x'], ['0.extra', 1], ['1', several.listed.data.series[0]]])('rejects a list with %s = %j', (path, value) => {
    const changes = changed(several.listed, ['data.series.' + path, value]);
    expect(() => api.parseYears(changes)).toThrow();
  });
  it('tells the step, the year and its place', () => {
    const {checking, computing, combining} = several.progress;
    expect(api.parseHypothesisJob(checking).progress).toMatchObject({stage: 'reading', year: {step: 'checking', number: 3, total: 20, year: 2008}});
    expect(api.parseHypothesisJob(computing).progress).toMatchObject({stage: 'evaluating', year: {step: 'computing', number: 7, total: 20, year: 2012}});
    expect(api.parseHypothesisJob(combining).progress?.year?.step).toBe('combining');
    expect(api.parseHypothesisJob(recorded.reading.json).progress?.year).toBeNull();
    for (const [path, value] of [['number', 21], ['number', 0], ['total', 31], ['step', 'other'], ['year', '2012'], ['extra', 1]] as const) {
      expect(() => api.parseHypothesisJob(changed(computing, ['data.progress.year.' + path, value]))).toThrow();
    }
  });
  it('reads the total and one row for each year', () => {
    const value = api.parseHypothesisDetail(several.twenty, setups);
    expect(value.years?.map(row => row.year)).toEqual(all);
    expect(value.years?.reduce((sum, row) => sum + row.comparison!.entries, 0)).toBe(value.comparison?.entries);
    expect([value.events_sha256, value.final, value.source.grids]).toEqual([null, null, []]);
    expect(value.censored).toHaveLength(value.summary.terminal.censored);
    expect(value.years?.[0].grids[0].timeframe_s).toBe(300);
    expect(api.parseHypothesisDetail(saved.sweep, setups).years).toBeNull();
  });
  const {data} = several.twenty;
  it.each<[string, [string, unknown][]]>([
    ['a missing year', [['years', data.years.slice(1)]]], ['years in another order', [['years', [...data.years].reverse()]]], ['a repeated year', [['years.1', data.years[0]]]],
    ['a year of other edges', [['years.3.end_us', data.years[4].end_us]]], ['another list in the request', [['request.years', all.filter(y => y !== 2010)]]],
    ['a request without the list', [['request.years', undefined]]], ['the format of one period', [['format', 'fx-hypothesis-v1']]], ['an unknown format', [['format', 'fx-hypothesis-years-v2']]],
    ['events that do not add up', [['event_count', data.event_count + 1]]],
    ['days that do not add up', [['comparison.days', data.comparison.days - 1]]],
    ['a year whose entries moved to a neighbour', [['years.0.comparison', data.years[1].comparison], ['years.1.comparison', data.years[0].comparison]]],
    ['a year without its comparison', [['years.5.comparison', undefined]]], ['a year without enough bars', [['years.5.grids.0.usable_bars', 1]]],
    ['a damaged year', [['years.5.summary.candidates', 1]]], ['a year without its journal', [['years.5.events_sha256', undefined]]],
    ['a journal of the total', [['events_sha256', data.years[0].events_sha256]]], ['bars of the total', [['source.grids', data.years[0].grids]]],
    ['a place among final checks', [['final_rank', 1]]],
  ])('shows no numbers for %s', (_name, changes) => {
    expect(() => api.parseHypothesisDetail(changed(several.twenty, ...changes.map(([path, next]): [string, unknown] => ['data.' + path, next])), setups)).toThrow('invalid_response');
  });
  it('never takes years into a result of one period', () => {
    expect(() => api.parseHypothesisDetail(changed(saved.sweep, ['data.years', data.years]), setups)).toThrow('invalid_response');
  });
  it('names the years of a history row', () => {
    const page = api.parseHypothesisHistory(several.history, setups, null), years = page.runs.map(row => row.overview?.years);
    expect(years).toEqual([[2006, 2010, 2025], [2023, 2024, 2025], undefined, all]);
    const at = several.history.data.runs.findIndex(row => 'years' in row);
    for (const wrong of [[2006, 2025, 2010], [2006, 2010], [], null]) {
      expect(() => api.parseHypothesisHistory(changed(several.history, [`data.runs.${at}.years`, wrong]), setups, null)).toThrow();
    }
  });
  it('knows that a refusal over missing years created nothing', () => {
    expect(api.launchFailure(new ApiError('years_not_loaded', 409))).toBe('rejected');
  });
});

describe('setups with a long life', () => {
  const both = api.parseSetups(longLife.setups), {detail, years} = longLife, long = both[3];
  it('are the current versions of the catalogue and wait in their own candles', () => {
    expect(both.map(s => s.current)).toEqual([false, false, true, true]);
    expect(both.map(api.longLife)).toEqual([false, false, true, true]);
    expect(long.parameters.filter(p => p.unit === 'setup').map(p => p.name)).toEqual(['sweep_bars']);
    expect(() => api.parseSetups(changed(saved.setups, ['data.setups.0.current', false], ['data.setups.1.current', false]))).toThrow('invalid_response');
  });
  it('tell who came waiting, who met a long gap and where the history begins', () => {
    const value = api.parseHypothesisDetail(detail, both);
    expect(value.summary.long).toEqual({carried_in: 2, long_gaps: {cases: 14, entries: 4}});
    expect(value.historyFrom).toBe(detail.data.history.known_from_us);
    expect(value.spec.parameters.sweep_bars).toBe(24);
    expect(api.parseHypothesisDetail(saved.sweep, both)).toMatchObject({historyFrom: null, summary: {long: null}, setup: {current: false}});
  });
  it.each<[string, [string, unknown][]]>([
    ['no carried cases', [['summary.carried_in', undefined]]], ['more carried cases than there are', [['summary.carried_in', 52]]],
    ['more entries over a gap than cases', [['summary.long_gaps.entries', 15]]], ['no history', [['history', undefined]]],
    ['a history known after the start', [['history.known_from_us', '1734656400000000']]], ['a history before the needed one', [['history.known_from_us', '1734300000000000']]],
    ['the rules of the earlier version', [['spec.window_rule', 'whole-bar-release-half-open-v1']]], ['bars of the earlier version', [['source.grids.0.bar_rule', undefined]]],
  ])('show no numbers for %s', (_name, changes) => {
    expect(() => api.parseHypothesisDetail(changed(detail, ...changes.map(([path, next]): [string, unknown] => ['data.' + path, next])), both)).toThrow('invalid_response');
  });
  it('never belong to an earlier version', () => {
    for (const [path, value] of [['summary.carried_in', 0], ['history', detail.data.history], ['spec.quality_rule', 'skip-silence-mark-long-gaps-v2']] as const) {
      expect(() => api.parseHypothesisDetail(changed(saved.sweep, ['data.' + path, value]), both)).toThrow('invalid_response');
    }
  });
  it('count a case that crossed the New Year once', () => {
    const value = api.parseHypothesisDetail(years, both), {data} = years, rows = value.years!;
    expect(data.handed_over).toBe(1);
    expect(rows[0].summary.candidates + rows[1].summary.candidates).toBe(value.summary.candidates + 1);
    expect(rows.map(row => row.summary.long?.carried_in)).toEqual([0, 1]);
    for (const [path, next] of [['handed_over', 0], ['handed_over', undefined], ['summary.carried_in', 1], ['summary.long_gaps.entries', 12]] as const) {
      expect(() => api.parseHypothesisDetail(changed(years, ['data.' + path, next]), both)).toThrow('invalid_response');
    }
  });
});

describe('setups of days, weeks and months', () => {
  const setups = api.parseSetups(calendar.setups), {day, weeks} = calendar;
  it('have limits of their own in the catalogue', () => {
    const wait = setups[2].parameters[0];
    expect([86400, 604800, 2592000].map(zone => api.maximumOf(wait, zone as api.ZoneTimeframe))).toEqual([500, 104, 24]);
    const at = 'data.setups.2.parameters.0.', broken = (path: string, value: unknown) => () => api.parseSetups(changed(calendar.setups, [at + path, value]));
    expect(broken('maximum_by_setup.604800', 11)).toThrow('invalid_response');  // Less than the usual twelve.
    expect(broken('maximum_by_setup.604800', 501)).toThrow('invalid_response');
    expect(broken('maximum_by_setup.7200', 5)).toThrow('invalid_response');
  });
  it('need one usable candle, not a share of them', () => {
    const value = api.parseHypothesisDetail(day, setups), rows = api.parseHypothesisDetail(weeks, setups).years!;
    expect(value.source.grids.map(g => g.timeframe_s)).toEqual([3600, 86400]);
    expect(rows.every(row => row.grids[1].session_bars >= 52)).toBe(true);
    const grid = (usable: number) => () => api.parseHypothesisDetail(changed(day, ['data.source.grids.1.usable_bars', usable]), setups);
    expect(grid(1)).not.toThrow();
    expect(grid(0)).toThrow('invalid_response');
  });
  it.each<[string, [string, unknown]]>([
    ['the rules of shorter candles', ['spec.window_rule', 'trading-bar-release-half-open-v2']], ['one rule of shorter candles', ['spec.quality_rule', 'skip-silence-mark-long-gaps-v2']],
    ['days built as short candles', ['source.grids.1.bar_rule', 'fx-quoted-bars-v1']], ['hours built as days', ['source.grids.0.bar_rule', 'fx-calendar-bars-v1']],
    ['a life longer than allowed', ['request.parameters.return_bars', 501]], ['an earlier version', ['request.setup', undefined]],
  ])('show no numbers for %s', (_name, [path, next]) => {
    expect(() => api.parseHypothesisDetail(changed(day, ['data.' + path, next]), setups)).toThrow('invalid_response');
  });
  it('are read from the history, but never for an earlier version', () => {
    const page = api.parseHypothesisHistory(calendar.history, setups, null);
    expect(page.runs.map(run => run.overview?.zone_tf_s)).toEqual([86400, 604800]);
    expect(() => api.parseHypothesisHistory(changed(calendar.history, ['data.runs.0.setup', undefined]), setups, null)).toThrow('invalid_response');
  });
});

describe('larger timeframes as a context', () => {
  const {setups, conditions} = api.parseCatalogue(topdown.catalogue), {one, two} = topdown, layers = two.data.request.context;
  it('the catalogue says what may be asked of them', () => {
    expect(conditions.map(c => c.id)).toEqual(['fvg_zone', 'trend']);
    expect(api.layerTimeframes(conditions[0])).toEqual([300, 900, 3600, 14400, 28800, 86400, 604800, 2592000]);
    expect(api.parseCatalogue(saved.setups).conditions).toEqual([]);
    for (const [path, value] of [['0.id', 'trend'], ['0.short', ' '], ['0.color', 'red'], ['0.bars.default.60', 5], ['0.bars.default.86400', 501], ['0.bars.default.86400', 0],
      ['0.bars.maximum.86400', undefined]] as const) {
      expect(() => api.parseCatalogue(changed(topdown.catalogue, ['data.conditions.' + path, value])), path).toThrow('invalid_response');
    }
  });
  it('are read with the groups of each layer and of both', () => {
    const value = api.parseHypothesisDetail(two, setups), {context, comparison} = value;
    expect(value.request.context).toEqual(layers);
    expect(context!.layers.map(l => api.contextStates.map(state => l.groups[state].entries))).toEqual([[83, 50, 6], [17, 119, 3]]);
    expect(context!.both!.groups.match.entries).toBe(two.data.context.both!.groups.match.entries);
    expect(comparison!.entries).toBe(139);
    expect(api.parseHypothesisDetail(one, setups).context!.both).toBeNull();
    expect(api.parseHypothesisDetail(longLife.detail, setups).context).toBeNull();
  });
  it.each<[string, [string, unknown][]]>([
    ['groups that do not add up', [['context.layers.0.groups.unknown.entries', 7]]], ['another layer in the answer', [['context.layers.0.bars', 6]]],
    ['no numbers for its layers', [['context', undefined]]], ['numbers for no layers', [['request.context', undefined]]], ['no numbers for both', [['context.both', undefined]]],
    ['less evidence than entries', [['context.entries', 138]]], ['an interval without a difference', [['context.layers.0.match_minus_other.difference_pp', null]]],
    ['no reason for a missing interval', [['context.layers.1.match_minus_other.difference_ci_reason', null]]],
    ['layers from the smallest', [['request.context', [...layers].reverse()], ['context.layers', [...two.data.context.layers].reverse()]]],
    ['a layer that is not larger', [['request.context.1.timeframe_s', 3600], ['context.layers.1.timeframe_s', 3600]]],
  ])('show no numbers for %s', (_name, changes) => {
    expect(() => api.parseHypothesisDetail(changed(two, ...changes.map(([path, next]): [string, unknown] => ['data.' + path, next])), setups)).toThrow('invalid_response');
  });
  it('are in every year of a run on several years', () => {
    // Every entry is unknown: the group is the whole, and the two others have nothing.
    const {years} = longLife, none = copy(topdown.one.data.context.layers[0].groups.unknown);
    const part = (whole: unknown) => ({layers: [{timeframe_s: 86400, condition: 'trend', bars: 20, candles: {usable: 1, silent: 0, gap: 0, not_loaded: 0},
      groups: {match: none, other: none, unknown: whole}, match_minus_other: {difference_pp: null, difference_ci_low_pp: null, difference_ci_high_pp: null, difference_ci_reason: 'insufficient_days'}}]});
    const all = years.data.comparison, asked = [{timeframe_s: 86400, condition: 'trend', bars: 20}];
    const value = changed(years, ['data.request.context', asked], ['data.context', {...part(all), entries: all.entries, evidence_sha256: 'a'.repeat(64)}],
      ...years.data.years.map((row, i): [string, unknown] => [`data.years.${i}.context`, part(row.comparison)]));
    expect(none.entries).toBe(0);
    expect(api.parseHypothesisDetail(value, setups).context!.layers[0].groups.unknown.entries).toBe(all.entries);
    expect(() => api.parseHypothesisDetail(changed(value, ['data.years.1.context', undefined]), setups)).toThrow('invalid_response');
    expect(() => api.parseHypothesisDetail(changed(value, ['data.years.1.context', part(years.data.years[0].comparison)]), setups)).toThrow('invalid_response');
  });
  it('are named in the history, and never for an earlier version', () => {
    const [run] = longLife.history.data.runs, page = (row: unknown) => api.parseHypothesisHistory(wire({runs: [row], next_after: null}), setups, null);
    const asked = [{timeframe_s: 86400, condition: 'trend', bars: 20}];
    expect(page({...run, context: asked}).runs[0].overview).toMatchObject({context: asked});
    expect(page(run).runs[0].overview).not.toHaveProperty('context');
    expect(() => page({...run, setup: undefined, context: asked})).toThrow('invalid_response');
    expect(() => page({...run, context: []})).toThrow('invalid_response');
  });
  it('are the last field of a request, so requests without them keep their text', () => {
    expect(Object.keys(api.hypothesisBody({...body, context: [{timeframe_s: 86400, condition: 'trend', bars: 20}]})).at(-1)).toBe('context');
    expect(JSON.stringify(api.hypothesisBody(body))).not.toContain('context');
  });
});
