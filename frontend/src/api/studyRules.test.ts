import { describe, expect, it } from 'vitest';
import fixture from './research.fixture.json';
import fvg from './fvgStudy.fixture.json';
import { parseOutcomePage, parseStreamedDetail } from './streamedStudy';
import { parseStreamedSpec, specRule } from './studyRules';

const hash = 'a'.repeat(64);
const artifact = 'streamed-study-artifact-v1_' + hash;
const wrap = (data: unknown) => ({data, meta: fixture.child.meta});

function syntheticSwing() {
  const {protocol, algorithm, numeric_profile, protocol_id, input_ref_id, outcomes, summaries} = fixture.child.data.output;
  const {bars, spec} = protocol.series;
  const {identity_json, provenance_json: _provenance, ...dataset} = bars.dataset;
  const {symbol, venue, market} = JSON.parse(identity_json).instrument;
  const revision_id = 'streamed-study-fixture-v1';
  const record = fixture.child.data.record;
  return {
    record: {id: record.id, created_us: record.created_us, parent_id: null, mode: 'synthetic',
      artifact_id: artifact, artifact_content_sha256: hash, artifact_manifest_sha256: hash, summary: null},
    protocol: {...protocol, series: {spec, bars: {...bars,
      dataset: {...dataset, revision_id, instrument: {symbol, venue, market}},
      quality: {...bars.quality, profile_id: revision_id}}}},
    algorithm, numeric_profile, protocol_id, input_ref_id, outcome_count: outcomes.length, summaries,
    interpretation: 'descriptive-price-return', availability: 'synthetic', executor: null,
    quality_scope: 'synthetic-fixture', source_record_sha256: null, prepared_bars_sha256: null, fx_evidence: null,
  };
}

describe('study rule registry', () => {
  it('parses only registered algorithms and describes each rule from its own spec', () => {
    const swing = parseStreamedSpec(fixture.child.data.output.protocol.series.spec);
    const bullish = parseStreamedSpec(fvg.bullish.detail.data.protocol.series.spec);
    if (swing.algorithm !== 'strict-window-swing-v1') throw Error('fixture');
    expect(specRule(swing).window(swing)).toEqual([Number(swing.left), Number(swing.right)]);
    expect(specRule(swing).body(swing)).toEqual({left: swing.left, right: swing.right, side: swing.side});
    expect(specRule(bullish).window(bullish)).toEqual([1, 1]);
    expect(specRule(bullish).body(bullish)).toEqual({rule: 'strict-three-candle-fvg-v1', direction: 'bullish'});
    expect([specRule(swing).formation, specRule(bullish).formation]).toEqual([false, true]);
    for (const algorithm of ['strict-window-swing-v2', 'toString', '__proto__', 1]) {
      expect(() => parseStreamedSpec({...fvg.bullish.detail.data.protocol.series.spec, algorithm})).toThrow('invalid_response');
    }
  });

  it('checks every Swing event row against the declared window, as FVG rows already were', () => {
    const detail = parseStreamedDetail(wrap(syntheticSwing()), fixture.child.data.record.id);
    const row = fixture.child.data.output.outcomes.find(r => r.cohort === 'event')!;
    const page = (r: typeof row) => wrap({artifact_id: artifact, offset: 0, outcome_count: detail.outcome_count,
      rows: [r], next_cursor: artifact + ':1', content_bytes: JSON.stringify(r).length + 1});
    expect(parseOutcomePage(page(row), detail, null, 1).rows).toEqual([row]);
    const step = BigInt(detail.protocol.series.bars.timeframe_s) * 1_000_000n;
    const shift = (value: string) => String(BigInt(value) + step);
    for (const mutate of [
      (r: typeof row) => { r.input_refs[0].start_us = shift(r.input_refs[0].start_us); },
      (r: typeof row) => { r.available_at_us = shift(r.available_at_us); },
      (r: typeof row) => { r.input_refs[1].coverage = 'unknown'; },
    ]) {
      const invalid = structuredClone(row);
      mutate(invalid);
      expect(() => parseOutcomePage(page(invalid), detail, null, 1)).toThrow('invalid_response');
    }
  });
});
