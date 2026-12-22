import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from './client';
import compared from './fixtures/hypothesis/comparison.json';
import recorded from './fixtures/hypothesis/recorded.json';
import gbpusd from './fixtures/hypothesis/summary-gbpusd.json';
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
const {parameters: _, ...bare} = recorded.body;
const body = api.hypothesisBody({...bare, parameters: {rejection_bars: 12, target_bars: 96, swing_left: 2, swing_right: 2, wick_numerator: 1, wick_denominator: 2}});
const wire = (data: unknown) => ({...recorded.emptyHistory.json, data});
const us = (date: string) => BigInt(Date.parse(date + 'T00:00:00Z')) * 1000n;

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
  it.each<[string, unknown]>([
    ['parameters.return_bars', 0], ['parameters.return_bars', 2881], ['parameters.return_bars', null], ['parameters.rejection_bars', '12'],
    ['parameters.target_bars', 1.5], ['parameters.swing_left', 33], ['parameters.swing_right', 0], ['parameters.wick_numerator', 3],
    ['parameters.wick_denominator', 0], ['parameters.extra', 1], ['observation_tf_s', 60], ['zone_tf_s', '3600'], ['direction', 'up'],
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

describe('hypothesis preflight', () => {
  it('reads one grid for 5 minutes and two for an hour', () => {
    const hour = api.parsePreflight(recorded.preflight.json, body);
    expect(hour.available && hour.source.grids.map(g => g.timeframe_s)).toEqual([300, 3600]);
    const five = api.parsePreflight(recorded.preflight5m.json, {...body, zone_tf_s: 300});
    expect(five.available && five.source.grids.length).toBe(1);
    expect(() => api.parsePreflight(recorded.preflight5m.json, body)).toThrow();
  });
  it('keeps the reason and the server message of a refusal', () => {
    expect(api.parsePreflight(recorded.coverage.json, body)).toEqual({available: false, reason: 'fx_study_insufficient_coverage',
      message: 'Недостатньо повних даних за період (14% з потрібних 90%)'});
    expect(api.parsePreflight(recorded.missingRevision.json, body)).toEqual({available: false, reason: 'fx_m1_revision_unavailable', message: null});
  });
  it.each<[string, unknown]>([
    ['data.source.dataset.series_id', 's2_' + '0'.repeat(64)], ['data.source.dataset.revision_id', '10000000-0000-4000-8000-000000000000'],
    ['data.source.dataset.manifest_sha256', '0'.repeat(64)], ['data.source.grids.0.usable_bars', 43], ['data.source.grids.0.usable_bars', 49],
    ['data.source.grids', []], ['data.reason', 'x'], ['data.source.dataset.identity_json', '{}'], ['data.extra', 1], ['meta.truncated', true],
  ])('rejects a check with %s = %j', (path, value) => {
    expect(() => api.parsePreflight(changed(recorded.preflight.json, [path, value]), body)).toThrow();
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
    ['reading', 'data.stage', 'writing'], ['reading', 'data.progress.timeframe_s', 60], ['reading', 'data.run_id', recorded.reading.json.data.job_id],
    ['reading', 'data.error_code', 'x'], ['failed', 'data.error_code', null], ['failed', 'data.progress', recorded.reading.json.data.progress],
    ['job_succeeded', 'data.run_id', null], ['job_succeeded', 'data.run_id', recorded.failed.json.data.job_id], ['job_succeeded', 'data.updated_us', '1'],
  ])('rejects %s with %s = %j', (name, path, value) => {
    expect(() => api.parseHypothesisJob(changed(recorded[name].json, [path, value]))).toThrow();
  });
});

describe('hypothesis result', () => {
  const detail = recorded.detail_succeeded.json;
  it('reads a recorded result and an empty one', () => {
    const value = api.parseHypothesisDetail(detail);
    expect(value.source.profile.symbol).toBe('EURUSD');
    expect(value.request.parameters.return_bars).toBeNull();
    expect(value.spec.return_bars).toBe(288);
    expect(value.summary.candidates).toBe(1);
    expect(api.parseHypothesisDetail(recorded.detail_empty.json).summary.candidates).toBe(0);
    expect(api.hypothesisSummary(gbpusd).terminal.reached).toBe(567);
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
    expect(() => api.hypothesisSummary(changed(gbpusd, ...changes))).toThrow('invalid_response');
  });
  it('needs three nulls when nothing reached the target', () => {
    expect(() => api.hypothesisSummary(changed(recorded.detail_empty.json.data.summary, ['bars_to_target.p25', '1']))).toThrow();
  });
  it.each<[string, unknown]>([
    ['data.spec.return_bars', 48], ['data.spec.direction', 'short'], ['data.spec.wick_numerator', 0], ['data.censored', []],
    ['data.source.dataset.revision_id', '10000000-0000-4000-8000-000000000000'], ['data.format', 'fx-hypothesis-v2'], ['data.events_sha256', 'x'],
  ])('rejects a result with %s = %j', (path, value) => {
    expect(() => api.parseHypothesisDetail(changed(detail, [path, value]))).toThrow();
  });
});

describe('comparison with random candles', () => {
  const value = compared.interval.data.comparison;
  it('is read from new results and absent from older ones', () => {
    const detail = api.parseHypothesisDetail(compared.interval);
    expect(detail.comparison?.difference_pp).toBe(value.difference_pp);
    expect(detail.comparison?.entries).toBe(detail.summary.reached_state.tracking);
    expect(api.parseHypothesisDetail(recorded.detail_succeeded.json).comparison).toBeNull();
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
    expect(() => api.parseHypothesisDetail(detail)).toThrow('invalid_response');
  });
});

describe('hypothesis history', () => {
  it('separates a damaged row from complete ones', () => {
    const page = api.parseHypothesisHistory(recorded.history.json, null);
    expect(page.runs.map(row => row.overview?.candidates ?? null)).toEqual([null, 0, 1]);
    expect(page.runs.map(row => row.overview?.reached ?? null)).toEqual([null, 0, 0]);
    expect(page.runs[2].overview?.parameters).toEqual(recorded.detail_succeeded.json.data.request.parameters);
    expect(api.parseHypothesisHistory(recorded.page.json, null, 1).next_after).toBe(page.runs[0].id);
    expect(api.parseHypothesisHistory(recorded.emptyHistory.json, null).runs).toEqual([]);
  });
  const rows = recorded.history.json.data.runs;
  it.each<[string, unknown[], string | null]>([
    ['a partly empty row', [{...rows[1], candidates: null}], null], ['a row with one value', [{...rows[0], symbol: 'EURUSD'}], null],
    ['a wrong order', [rows[1], rows[0]], null], ['a repeated row', [rows[1], rows[1]], null], ['the cursor row again', [rows[1]], rows[1].id],
    ['a reversed period', [{...rows[1], end_us: rows[1].start_us}], null],
    ['more reached than zones', [{...rows[2], reached: 2}], null], ['a row without parameters', [{...rows[2], parameters: null}], null],
    ['a row without reached', [Object.fromEntries(Object.entries(rows[2]).filter(([key]) => key !== 'reached'))], null],
    ['an unknown parameter', [{...rows[2], parameters: {...rows[2].parameters, extra: 1}}], null],
    ['a missing return_bars', [{...rows[2], parameters: {...rows[2].parameters, return_bars: undefined}}], null],
    ['a shadow above the whole candle', [{...rows[2], parameters: {...rows[2].parameters, wick_numerator: 3}}], null],
    ['a damaged row with parameters left', [{...rows[0], parameters: rows[2].parameters}], null],
  ])('rejects %s', (_name, runs, after) => {
    expect(() => api.parseHypothesisHistory(wire({runs, next_after: null}), after)).toThrow();
  });
  it('leaves out runs of other setups and keeps the cursor behind them', () => {
    const other = {...rows[1], setup: 'swing-sweep-reclaim-v1', parameters: {sweep_bars: 288, reclaim_bars: null}};
    const page = api.parseHypothesisHistory(wire({runs: [rows[0], other], next_after: other.id}), null, 2);
    expect(page.runs.map(row => row.id)).toEqual([rows[0].id]);
    expect(page.next_after).toBe(other.id);
    expect(() => api.parseHypothesisHistory(wire({runs: [other, rows[0]], next_after: null}), null)).toThrow();
    expect(() => api.parseHypothesisHistory(wire({runs: [{...other, setup: 'Sweep'}], next_after: null}), null)).toThrow();
  });
  it('rejects a cursor that is not the last row of a full page', () => {
    expect(() => api.parseHypothesisHistory(wire({runs: rows, next_after: rows[2].id}), null)).toThrow();
    expect(() => api.parseHypothesisHistory(wire({runs: rows, next_after: rows[0].id}), null, 3)).toThrow();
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
  it.each(['job_busy', 'study_job_limit', 'disk_capacity', 'disk_free_floor', 'study_unavailable', 'fx_study_insufficient_coverage'])('%s means nothing was created', async code => {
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
});
