import { describe, expect, it } from 'vitest';
import fixture from './research.fixture.json';
import qualified from './qualifiedStudy.fixture.json';
import fvg from './fvgStudy.fixture.json';
import tickRun from './fixtures/fx-study/detail-ticks.json';
import { matchesStudyRule, parseOutcomePage, parseStreamedDetail, parseStreamedHistory, parseStreamedPreflight, parseStreamedStatistics, parseStudyCapacity, streamedBody } from './streamedStudy';
import { parseIntent, readIntent, saveIntent, STUDY_INTENT, studyFormat } from '../features/research/studyIntent';

const hash = 'a'.repeat(64);
const artifact = 'streamed-study-artifact-v1_' + hash;
const parameters = {rule: 'high', start_us: '1', end_us: '2', horizons_us: ['1', '2']};
const wrap = (data: unknown) => ({data, meta: fixture.child.meta});
const id = fixture.child.data.record.id;

function syntheticDetail() {
  const {protocol, algorithm, numeric_profile, protocol_id, input_ref_id, outcomes, summaries} = fixture.child.data.output;
  const {bars, spec} = protocol.series;
  const {identity_json, provenance_json, ...dataset} = bars.dataset;
  const {symbol, venue, market} = JSON.parse(identity_json).instrument;
  const revision_id = 'streamed-study-fixture-v1';
  return {
    record: {id, created_us: fixture.child.data.record.created_us, parent_id: null, mode: 'synthetic',
      artifact_id: artifact, artifact_content_sha256: hash, artifact_manifest_sha256: hash, summary: null},
    protocol: {...protocol, series: {spec, bars: {...bars,
      dataset: {...dataset, revision_id, instrument: {symbol, venue, market}},
      quality: {...bars.quality, profile_id: revision_id}}}},
    algorithm, numeric_profile, protocol_id, input_ref_id, outcome_count: outcomes.length, summaries,
    interpretation: 'descriptive-price-return', availability: 'synthetic', executor: null,
    quality_scope: 'synthetic-fixture', source_record_sha256: null, prepared_bars_sha256: null, fx_evidence: null,
  };
}

describe('streamed Research DTOs', () => {
  it('decodes both native body shapes and preserves the frozen Swing JSON', () => {
    const swing = qualified.frozen_body;
    expect(Object.keys(streamedBody(swing))).toEqual(['series_id', 'revision_id', 'manifest_sha256', 'start_us', 'end_us',
      'timeframe_s', 'left', 'right', 'side', 'horizons_us', 'max_delay_us', 'controls_us', 'overlap', 'quality_sha256']);
    expect(streamedBody(swing)).toEqual(swing);
    expect(streamedBody(fvg.bullish.body)).toEqual(fvg.bullish.body);
    expect(streamedBody(fvg.bearish.body)).toEqual(fvg.bearish.body);
    expect(streamedBody({...swing, baseline: true})).toEqual({...swing, baseline: true});
    for (const invalid of [
      {...fvg.bullish.body, left: '1'}, {...fvg.bullish.body, right: '1'}, {...fvg.bullish.body, side: 'high'},
      {...fvg.bullish.body, direction: 'high'}, {...fvg.bullish.body, rule: 'future-rule'},
      {...fvg.bullish.body, direction: undefined}, {...swing, rule: undefined}, {...swing, direction: 'bearish'},
      {...swing, baseline: false}, {...swing, baseline: null}, {...swing, baseline: 1},
    ]) expect(() => streamedBody(invalid)).toThrow('invalid_response');
  });

  it('reads a frozen FVG intent after reload and rejects mixed, incomplete and legacy envelopes', () => {
    const {quality_sha256, protocol_id, input_ref_id, source_record_sha256} = fvg.bullish.preflight.data;
    const frozen = {version: 'study-intent-streamed-v1', body: {...fvg.bullish.body, quality_sha256},
      proof: {protocol_id, input_ref_id, source_record_sha256}, key: id, job_id: null};
    let raw: string | null = null;
    const storage = {
      getItem: (key: string) => key === STUDY_INTENT ? raw : null,
      setItem: (key: string, value: string) => { if (key === STUDY_INTENT) raw = value; },
    } as Storage;
    saveIntent(storage, parseIntent(frozen));
    expect(readIntent(storage)).toEqual(frozen);
    expect(() => parseIntent({...frozen, body: {...frozen.body, side: 'high'}})).toThrow();
    expect(() => parseIntent({...frozen, body: fvg.bullish.body})).toThrow();
    expect(() => parseIntent({...frozen, version: 'study-intent-v1'})).toThrow();
  });

  it.each(['bullish', 'bearish', 'empty'] as const)('reads the captured %s FVG detail, page and statistics', name => {
    const run = fvg[name];
    const detail = parseStreamedDetail(run.detail, run.detail.data.record.id);
    expect(matchesStudyRule(streamedBody(run.body), detail.protocol.series.spec)).toBe(true);
    expect(matchesStudyRule(streamedBody(qualified.frozen_body), detail.protocol.series.spec)).toBe(false);
    if (name === 'bullish') expect(matchesStudyRule(streamedBody(fvg.bearish.body), detail.protocol.series.spec)).toBe(false);
    expect(parseOutcomePage(run.outcomes, detail, null, 10).rows).toEqual(run.outcomes.data.rows);
    const cell = parseStreamedStatistics(run.statistics, detail).cells.find(cell => cell.cohort === 'event');
    expect([cell?.anchors, cell?.eligible, cell?.censored, cell?.mean_return]).toEqual({
      bullish: [5, 4, 1, '-0.006278107006'],
      bearish: [3, 3, 0, '-0.011433172303'],
      empty: [0, 0, 0, null],
    }[name]);
  });

  it('requires null FX evidence on a saved crypto result', () => {
    const {detail: current} = fvg.bullish;
    const id = current.data.record.id;
    expect(parseStreamedDetail(current, id).fx_evidence).toBeNull();

    const missing = structuredClone(current);
    Reflect.deleteProperty(missing.data, 'fx_evidence');
    expect(() => parseStreamedDetail(missing, id)).toThrow('invalid_response');
    const fx = {series_family: 'fx-m1-bid-v1'};
    expect(() => parseStreamedDetail({...current, data: {...current.data, fx_evidence: fx}}, id))
      .toThrow('invalid_response');
    expect(() => parseStreamedDetail({...current, data: {...current.data,
      quality_scope: 'fx-session-bar-coverage', fx_evidence: fx}}, id)).toThrow('invalid_response');
  });

  it('rejects mixed specs and corrupt FVG reference/confirmation times', () => {
    const {detail, outcomes} = fvg.bullish;
    const id = detail.data.record.id;
    const mixed = structuredClone(detail);
    Object.assign(mixed.data.protocol.series.spec, {left: '1'});
    expect(() => parseStreamedDetail(mixed, id)).toThrow('invalid_response');
    const parsed = parseStreamedDetail(detail, id);
    for (const mutate of [
      (row: typeof outcomes.data.rows[number]) => row.input_refs.reverse(),
      (row: typeof outcomes.data.rows[number]) => row.input_refs.pop(),
      (row: typeof outcomes.data.rows[number]) => { row.available_at_us = row.event_time_us; },
      (row: typeof outcomes.data.rows[number]) => { row.input_refs[2].coverage = 'unknown'; },
    ]) {
      const invalid = structuredClone(outcomes);
      mutate(invalid.data.rows.find(row => row.cohort === 'event')!);
      invalid.data.content_bytes = invalid.data.rows.reduce((n, row) => n + JSON.stringify(row).length + 1, 0);
      expect(() => parseOutcomePage(invalid, parsed, null, 10)).toThrow('invalid_response');
    }
  });

  it('accepts distinct comparison cohorts at the same horizon and checks the baseline grid', () => {
    const run = fvg.bullish;
    const raw = run.detail.data;
    const detail = parseStreamedDetail(wrap({
      ...raw, protocol: {...raw.protocol, baseline: true}, outcome_count: raw.outcome_count + 5,
      summaries: [...raw.summaries, {...raw.summaries[1], cohort: 'baseline', anchors: 5, eligible: 5, mean_denominator: 5}],
    }), raw.record.id);
    const stats = run.statistics.data;
    const baseline = {...stats.cells[1], cohort: 'baseline', anchors: 5, eligible: 5,
      positive: {...stats.cells[1].positive, count: 5}};
    const {control_eligible, ...difference} = stats.comparisons[0];
    expect(control_eligible).toBe(1);
    const comparison = {...difference, comparison_cohort: 'baseline', baseline_eligible: 5};
    const data = {...stats, outcome_count: detail.outcome_count, cells: [...stats.cells, baseline],
      comparisons: [...stats.comparisons, comparison]};
    expect(parseStreamedStatistics(wrap(data), detail).comparisons).toHaveLength(2);
    for (const comparisons of [[comparison, comparison], [comparison], [stats.comparisons[0]],
      [stats.comparisons[0], {...comparison, baseline_eligible: 4}]]) {
      expect(() => parseStreamedStatistics(wrap({...data, comparisons}), detail)).toThrow('invalid_response');
    }
    const control = run.outcomes.data.rows.find(row => row.cohort === 'control')!;
    const row = {...control, cohort: 'baseline'};
    const page = (r: typeof row) => wrap({...run.outcomes.data, rows: [r],
      outcome_count: detail.outcome_count, next_cursor: detail.record.artifact_id + ':1',
      content_bytes: JSON.stringify(r).length + 1});
    expect(parseOutcomePage(page(row), detail, null, 1).rows[0].cohort).toBe('baseline');
    const offGrid = String(BigInt(row.event_time_us) + 60_000_000n);
    expect(() => parseOutcomePage(page({...row, event_time_us: offGrid, available_at_us: offGrid}), detail, null, 1))
      .toThrow('invalid_response');
    expect(() => parseStreamedDetail(wrap({...syntheticDetail(), protocol: {...syntheticDetail().protocol, baseline: true}}), id))
      .toThrow('invalid_response');
  });
  it('keeps unavailable states separate and requires complete native proof for admission', () => {
    const base = {mode: 'native', availability: 'latest-final-not-point-in-time', max_bars: 20480,
      available: false, reason: 'native_store_unconfigured', quality_scope: null, quality_sha256: null,
      protocol_id: null, input_ref_id: null, source_record_sha256: null, message: null, fx_evidence: null};
    expect(parseStreamedPreflight(wrap(base)).available).toBe(false);
    expect(() => parseStreamedPreflight(wrap({...base, mode: 'synthetic'}))).toThrow('invalid_response');
    expect(() => parseStreamedPreflight(wrap({...base, available: true, reason: null}))).toThrow('invalid_response');
  });

  it.each([fvg.bullish.preflight, fvg.unavailable])(
    'requires null message and FX evidence in crypto preflight (%#)',
    current => {
      expect(parseStreamedPreflight(current)).toMatchObject({
        available: current.data.available, message: null, fx_evidence: null,
      });

      for (const [key, invalid] of [
        ['message', 'Недостатньо даних'],
        ['fx_evidence', {family: 'fx-m1-bid-v1'}],
      ] as const) {
        const missing = structuredClone(current);
        Reflect.deleteProperty(missing.data, key);
        expect(() => parseStreamedPreflight(missing)).toThrow('invalid_response');
        expect(() => parseStreamedPreflight({...current, data: {...current.data, [key]: invalid}}))
          .toThrow('invalid_response');
      }
    },
  );

  it('admits at most 20480 native bars and keeps pre-existing intent on the legacy contract', () => {
    const body = qualified.frozen_body;
    const end = (bars: number) => (BigInt(body.start_us) + BigInt(bars) * 60_000_000n).toString();
    const legacy = {version: 'study-intent-v1', key: id, job_id: null, body};
    expect(studyFormat(parseIntent(legacy))).toBe('legacy');
    expect(streamedBody({...body, end_us: end(20480)}).end_us).toBe(end(20480));
    expect(() => streamedBody({...body, end_us: end(20481)})).toThrow('invalid_response');
    expect(() => parseIntent({...legacy, body: {...body, end_us: end(20480)}})).toThrow('invalid_response');
    expect(() => parseIntent({...legacy, version: 'study-intent-streamed-v1'})).toThrow('invalid_response');
  });

  it('validates synthetic lineage and requires newest-first history', () => {
    const data = syntheticDetail();
    const parsed = parseStreamedDetail(wrap(data), id);
    expect(parsed.record.mode).toBe('synthetic');
    expect(parsed.summaries.some(s => s.mean_return === '0.000000000000')).toBe(true);
    expect(() => parseStreamedDetail(wrap({...data, record: {...data.record, mode: 'native'}}), id)).toThrow('invalid_response');
    expect(() => parseStreamedDetail(wrap({...data, outcome_count: 0}), id)).toThrow('invalid_response');
    expect(() => parseStreamedHistory(wrap({runs: [data.record], next_after: null}), id, 25)).toThrow('invalid_response');
    expect(() => parseStreamedHistory(wrap({runs: [data.record], next_after: id}), null, 25)).toThrow('invalid_response');
    expect(parseStreamedHistory(wrap({runs: [data.record], next_after: id}), null, 1).runs).toHaveLength(1);

    const run = (n: number, created_us: string) => ({...data.record, id: id.slice(0, -1) + n, created_us});
    const order = (...runs: object[]) => parseStreamedHistory(wrap({runs, next_after: null}), null, 25).runs.length;
    expect(order(run(1, '30'), run(9, '20'), run(5, '20'), run(7, '10'))).toBe(4);
    for (const [first, second] of [[run(1, '20'), run(2, '30')], [run(1, '20'), run(2, '20')], [run(1, '20'), run(1, '20')]]) {
      expect(() => order(first, second)).toThrow('invalid_response');
    }
  });

  it('accepts null and consistent FX and crypto run summaries', () => {
    const row = syntheticDetail().record;
    const fx = {market: 'fx', symbol: 'EURUSD', instrument_market: 'forex',
      timeframe_s: '60', series_family: 'fx-ticks-bid-v1', ...parameters};
    const crypto = {market: 'crypto', symbol: 'BTCUSDT', instrument_market: 'usd_m_perpetual',
      timeframe_s: '300', series_family: null, ...parameters};
    for (const summary of [null, fx, {...fx, series_family: 'fx-m1-bid-v1'}, crypto]) {
      const record = {...row, mode: summary === null ? 'synthetic' : 'native', summary};
      expect(parseStreamedHistory(wrap({runs: [record], next_after: null}), null, 25).runs).toEqual([record]);
    }
    const {start_us, end_us, horizons_us} = fvg.bullish.body;
    expect(parseStreamedDetail(fvg.bullish.detail, fvg.bullish.detail.data.record.id).record.summary)
      .toEqual({...crypto, instrument_market: 'spot', timeframe_s: '60', rule: 'bullish', start_us, end_us, horizons_us});
  });

  it.each([fvg.bullish.detail, tickRun])('rejects a detail whose summary describes another run', wire => {
    const {summary, id} = wire.data.record;
    const other = {...summary, symbol: 'ETHUSDT', timeframe_s: '300', rule: 'low', start_us: '0',
      end_us: String(BigInt(summary.end_us) + 1n), horizons_us: ['1'], instrument_market: 'usd_m_perpetual'};
    for (const key of ['symbol', 'timeframe_s', 'rule', 'start_us', 'end_us', 'horizons_us', 'instrument_market'] as const) {
      const record = {...wire.data.record, summary: {...summary, [key]: other[key]}};
      expect(() => parseStreamedDetail({...wire, data: {...wire.data, record}}, id), key).toThrow('invalid_response');
    }
  });

  it('rejects invalid or inconsistent run summaries', () => {
    const row = syntheticDetail().record;
    const fx = {market: 'fx', symbol: 'EURUSD', instrument_market: 'forex',
      timeframe_s: '60', series_family: 'fx-m1-bid-v1', ...parameters};
    expect(() => parseStreamedHistory(wrap({runs: [{...row, mode: 'native', summary: fx}], next_after: null}), null, 25)).not.toThrow();
    const parse = (summary: unknown) =>
      parseStreamedHistory(wrap({runs: [{...row, mode: 'native', summary}], next_after: null}), null, 25);
    for (const summary of [
      {...fx, extra: true}, {...fx, series_family: 'unknown'}, {...fx, market: 'crypto'},
      {...fx, series_family: null}, {...fx, instrument_market: 'spot'},
      {...fx, symbol: 'eurusd'}, {...fx, timeframe_s: '1.5'}, undefined,
      {...fx, rule: 'strict-three-candle-fvg-v1'}, {...fx, start_us: '2'}, {...fx, end_us: '-1'},
      {...fx, horizons_us: []}, {...fx, horizons_us: ['0']}, {...fx, horizons_us: ['2', '1']}, {...fx, horizons_us: '1'},
    ]) expect(() => parse(summary)).toThrow('invalid_response');
  });

  it('binds rows and next cursor to artifact, count, offset and canonical byte cap', () => {
    const detail = parseStreamedDetail(wrap(syntheticDetail()), id);
    const row = fixture.child.data.output.outcomes.find(row => row.return_ratio === null)!;
    const data = {artifact_id: artifact, offset: 0, outcome_count: detail.outcome_count, rows: [row],
      next_cursor: artifact + ':1', content_bytes: JSON.stringify(row).length + 1};
    expect(parseOutcomePage(wrap(data), detail, null, 1).rows[0].return_ratio).toBeNull();
    for (const patch of [{artifact_id: artifact.replace(/a$/, 'b')}, {offset: 1}, {outcome_count: 0},
      {next_cursor: artifact + ':2'}, {content_bytes: 262145}, {content_bytes: 1}]) {
      expect(() => parseOutcomePage(wrap({...data, ...patch}), detail, null, 1)).toThrow('invalid_response');
    }
    expect(() => parseOutcomePage(wrap(data), detail, artifact.replace(/a$/, 'b') + ':0', 1)).toThrow('invalid_response');
    expect(() => parseOutcomePage(wrap(data), detail, null, 101)).toThrow('invalid_response');
  });

  it('binds statistics to saved identity, per-horizon summaries and eligible denominators', () => {
    const fixtureDetail = syntheticDetail();
    const saved = {...fixtureDetail, summaries: fixtureDetail.summaries.map((s, i) => i !== 3 ? s : {
      ...s, eligible: 0, censored: 2, mean_denominator: 0, mean_return: null, censored_reasons: {missing_end: 2},
    })};
    const detail = parseStreamedDetail(wrap(saved), id);
    const zero = '0.000000000000';
    const half = {count: 1, share: '0.500000000000'};
    const none = {count: 0, share: zero};
    const unavailable = {count: 0, share: null};
    const signs = [[half, half, none], [none, half, half], [none, half, half], [unavailable, unavailable, unavailable]];
    const cells = saved.summaries.map(({mean_denominator, censored_reasons, ...summary}, i) => ({
      ...summary, positive: signs[i][0], negative: signs[i][1], zero: signs[i][2], minimum_return: summary.mean_return,
      p25_return: summary.mean_return, median_return: summary.mean_return, p75_return: summary.mean_return, maximum_return: summary.mean_return,
      independent_clusters: summary.eligible, mean_ci_low: summary.mean_return, mean_ci_high: summary.mean_return, insufficient_evidence: true,
    }));
    const comparisons = [{horizon_us: '60000000', event_eligible: 2, control_eligible: 2, mean_difference: '0.045454545454',
      difference_ci_low: null, difference_ci_high: null, difference_ci_reason: 'resample_missing_cohort', insufficient_evidence: true}];
    const legacy = {profile: 'streamed-study-descriptive-v1', record: detail.record, outcome_count: detail.outcome_count, cells, comparisons};
    const data = {...legacy, statistics_profile: 'cluster-bootstrap-2000-p2.5-p97.5-min30-v1',
      trial_status: 'exploratory', trials_in_snapshot: null, trial_rank: null, trials_on_revision: null};
    const parsed = parseStreamedStatistics(wrap(data), detail);
    expect(parsed.comparisons).toEqual(comparisons);
    expect(parsed.cells.some(cell => cell.mean_return === zero)).toBe(true);
    const empty = cells.findIndex(cell => !cell.eligible);
    expect(parsed.cells[empty].median_return).toBeNull();
    for (const changed of [
      legacy,
      {...data, trials_in_snapshot: 1, trial_rank: 1, trials_on_revision: 1},
      {...data, statistics_profile: 'unknown'},
      {...data, cells: cells.map((cell, i) => i === empty ? {...cell, independent_clusters: 1} : cell)},
      {...data, cells: cells.map((cell, i) => i === 0 ? {...cell, insufficient_evidence: false} : cell)},
      {...data, cells: cells.map((cell, i) => i === 0 ? {...cell, mean_ci_high: null} : cell)},
      {...data, comparisons: [{...comparisons[0], difference_ci_reason: null}]},
      {...data, record: {...data.record, id: fixture.parent.data.record.id}},
      {...data, record: {...data.record, artifact_content_sha256: 'b'.repeat(64)}},
      {...data, cells: cells.map((cell, i) => i === empty ? {...cell, median_return: zero} : cell)},
      {...data, cells: cells.map((cell, i) => i === empty ? {...cell, positive: {count: 1, share: null}} : cell)},
      {...data, cells: cells.map((cell, i) => i === empty ? {...cell, positive: {count: 0, share: zero}} : cell)},
      {...data, cells: cells.map((cell, i) => i === empty ? {...cell, mean_return: zero} : cell)},
      {...data, cells: cells.slice(1)},
      {...data, comparisons: []},
      {...data, comparisons: [...comparisons, {horizon_us: cells[empty].horizon_us, event_eligible: 1, control_eligible: 0, mean_difference: zero}]},
    ]) expect(() => parseStreamedStatistics(wrap(changed), detail)).toThrow('invalid_response');
  });
});

describe('study ledger capacity (LQA-03)', () => {
  const meta = {request_id: '45a6f41b-044e-4c4c-9141-1f9d5582ecc8', series_id: null, revision_id: null,
    config_hash: null, next_cursor: null, truncated: false, quality_summary: null};
  const data = {jobs: {used: '500', limit: '512', prunable: '12'}, runs: {used: '3', limit: '512'}, retention_days: '30'};
  it('parses the read-only counts and rejects impossible values', () => {
    expect(parseStudyCapacity({data, meta})).toEqual(data);
    for (const bad of [
      {...data, jobs: {...data.jobs, prunable: '501'}},
      {...data, runs: {used: '0', limit: '0'}},
      {...data, jobs: {...data.jobs, used: '-1'}},
      {...data, extra: '1'},
    ]) expect(() => parseStudyCapacity({data: bad, meta})).toThrow();
  });
});
