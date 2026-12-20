import { describe, expect, it } from 'vitest';
import fixture from './research.fixture.json';
import qualified from './qualifiedStudy.fixture.json';
import { parseOutcomePage, parseStreamedDetail, parseStreamedHistory, parseStreamedPreflight, parseStreamedStatistics, streamedBody } from './streamedStudy';
import { parseIntent, studyFormat } from '../features/research/studyIntent';

const hash = 'a'.repeat(64);
const artifact = 'streamed-study-artifact-v1_' + hash;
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
      artifact_id: artifact, artifact_content_sha256: hash, artifact_manifest_sha256: hash},
    protocol: {...protocol, series: {spec, bars: {...bars,
      dataset: {...dataset, revision_id, instrument: {symbol, venue, market}},
      quality: {...bars.quality, profile_id: revision_id}}}},
    algorithm, numeric_profile, protocol_id, input_ref_id, outcome_count: outcomes.length, summaries,
    interpretation: 'descriptive-price-return', availability: 'synthetic', executor: null,
    quality_scope: 'synthetic-fixture', source_record_sha256: null, prepared_bars_sha256: null,
  };
}

describe('streamed Research DTOs', () => {
  it('keeps unavailable states separate and requires complete native proof for admission', () => {
    const base = {mode: 'native', availability: 'latest-final-not-point-in-time', max_bars: 20480,
      available: false, reason: 'native_store_unconfigured', quality_scope: null, quality_sha256: null,
      protocol_id: null, input_ref_id: null, source_record_sha256: null};
    expect(parseStreamedPreflight(wrap(base)).available).toBe(false);
    expect(() => parseStreamedPreflight(wrap({...base, mode: 'synthetic'}))).toThrow('invalid_response');
    expect(() => parseStreamedPreflight(wrap({...base, available: true, reason: null}))).toThrow('invalid_response');
  });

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

  it('validates synthetic lineage and requires ordered history keys', () => {
    const data = syntheticDetail();
    const parsed = parseStreamedDetail(wrap(data), id);
    expect(parsed.record.mode).toBe('synthetic');
    expect(parsed.summaries.some(s => s.mean_return === '0.000000000000')).toBe(true);
    expect(() => parseStreamedDetail(wrap({...data, record: {...data.record, mode: 'native'}}), id)).toThrow('invalid_response');
    expect(() => parseStreamedDetail(wrap({...data, outcome_count: 0}), id)).toThrow('invalid_response');
    expect(() => parseStreamedHistory(wrap({runs: [data.record], next_after: null}), id, 25)).toThrow('invalid_response');
    expect(() => parseStreamedHistory(wrap({runs: [data.record], next_after: id}), null, 25)).toThrow('invalid_response');
    expect(parseStreamedHistory(wrap({runs: [data.record], next_after: id}), null, 1).runs).toHaveLength(1);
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
    }));
    const comparisons = [{horizon_us: '60000000', event_eligible: 2, control_eligible: 2, mean_difference: '0.045454545454'}];
    const data = {profile: 'streamed-study-descriptive-v1', record: detail.record, outcome_count: detail.outcome_count, cells, comparisons};
    const parsed = parseStreamedStatistics(wrap(data), detail);
    expect(parsed.comparisons).toEqual(comparisons);
    expect(parsed.cells.some(cell => cell.mean_return === zero)).toBe(true);
    const empty = cells.findIndex(cell => !cell.eligible);
    expect(parsed.cells[empty].median_return).toBeNull();
    for (const changed of [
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
