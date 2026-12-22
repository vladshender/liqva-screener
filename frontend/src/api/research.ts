// Read-only accepted PR09A/B/C wire contracts. No job lifecycle or frontend statistics.
import { integer, object, request, text } from './client';
import { array, hash, one, pattern, shape, uuid } from './native';
import { parseInstrument } from './v2';

const fail = (): never => { throw Error('invalid_response'); };
const nullable = <T>(p: (v: unknown) => T) => (v: unknown): T | null => v === null ? null : p(v);
const bool = one(true, false);
const version = pattern(/^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}$/);
const prefixed = (prefix: string) => pattern(new RegExp(`^${prefix}_[0-9a-f]{64}$`));
const bounded = (max: bigint, min = 0n) => (v: unknown): string => {
  const s = integer(v); if (BigInt(s) < min || BigInt(s) > max) fail(); return s;
};
const time = bounded(4102444800000000n), positiveTime = bounded(4102444800000000n, 1n);
const ratio = pattern(/^-?(0|[1-9][0-9]{0,87})\.[0-9]{12}$/);
const price = (v: unknown) => {
  const s = pattern(/^(0|[1-9][0-9]{0,37})(\.[0-9]{1,8})?$/)(v);
  if (!/[1-9]/.test(s) || s.replace('.', '').length > 38) fail(); return s;
};
// Summary counters are JSON integers in the accepted kernel payload (not IntegerText).
// Validate the tiny exact domain, then expose lossless strings to presentation.
const count = (v: unknown): string => typeof v === 'number' && Number.isInteger(v) && v >= 0 && v <= 256 ? String(v) : fail();
const reason = one('overlap_rejected', 'excess_start_delay', 'excess_end_delay', 'missing_prefix',
  'gap', 'unknown', 'excluded', 'empty_ohlc', 'coverage_not_proven', 'horizon_outside_range', 'missing_end');
export const studyCohort = one('event', 'control', 'baseline');
const range = (v: unknown) => {
  const r = shape({start_us: time, end_us: time})(v);
  if (BigInt(r.start_us) >= BigInt(r.end_us)) fail(); return r;
};
const ordered = (values: string[]) => { if (values.some((v, i) => i > 0 && BigInt(v) <= BigInt(values[i - 1]))) fail(); };
const identity = shape({identity_version: one('series-v2'), instrument: parseInstrument,
  event_kind: one('agg_trade'), feed: one('agg'), source_profile: one('synthetic_fixture', 'vision_archive'),
  source_profile_version: version, time_profile: one('fixture-epoch-us-v1', 'fixture-epoch-ms-v1', 'binance-spot-date-unit-v1', 'binance-perp-epoch-ms-v1'),
  numeric_profile: shape({id: one('decimal38-8-8-v1'), precision: one('38'), price_scale: one('8'), qty_scale: one('8')}),
  instrument_spec_version: version, normalizer_version: one('v2'), schema_version: one('v2')});
const dataset = shape({instrument_id: prefixed('i2'), series_id: prefixed('s2'),
  revision_id: (v: unknown) => v === 'synthetic-revision-v1' ? v : uuid(v), manifest_sha256: hash,
  identity_json: text, provenance_json: (v: unknown) => typeof v === 'string' && v.length <= 1024 * 1024 ? v : fail(), pin_id: nullable(uuid)});
export const studyTimeframe = one('60', '300', '900', '3600', '14400', '86400');
export const FVG_RULE = 'strict-three-candle-fvg-v1';
export const fvgDirection = one('bullish', 'bearish');
export const parseSwingSpec = shape({algorithm: one('strict-window-swing-v1'), basis: one('high-low'),
  left: bounded(128n, 1n), right: bounded(128n, 1n), side: one('high', 'low'), tie_policy: one('strict'), timeframe_s: studyTimeframe});
export const parseFvgSpec = shape({algorithm: one(FVG_RULE), timeframe_s: studyTimeframe, direction: fvgDirection});
// E3-pre: path outcomes are opt-in; their keys exist only on runs that asked for them.
const split = (v: unknown, key: string): [Record<string, unknown>, unknown] => {
  const {[key]: extra, ...rest} = object(v);
  return [rest, extra];
};
const bps = (v: unknown) => v === null ? null : pattern(/^[1-9][0-9]{0,5}$/)(v);
const pathBarriers = (v: unknown) => {
  const b = shape({upper_bps: bps, lower_bps: bps})(v);
  if ((b.upper_bps !== null && Number(b.upper_bps) > 100000) || (b.lower_bps !== null && Number(b.lower_bps) >= 10000)) fail();
  return b;
};
export type PathBarriers = ReturnType<typeof pathBarriers>;
const pathTouch = one('upper', 'lower', 'ambiguous', 'none', null);
export const parseStudyPath = (v: unknown) => {
  const p = shape({mfe_ratio: nullable(ratio), mae_ratio: nullable(ratio), touch: pathTouch,
    touch_available_at_us: nullable(time), reason: one(null, 'outcome_unavailable')})(v);
  if (p.reason !== null ? p.mfe_ratio !== null || p.mae_ratio !== null || p.touch !== null || p.touch_available_at_us !== null :
    p.mfe_ratio === null || p.mae_ratio === null || p.mfe_ratio.startsWith('-') ||
    (p.mae_ratio !== '0.000000000000' && !p.mae_ratio.startsWith('-')) ||
    (p.touch_available_at_us === null) !== (p.touch === null || p.touch === 'none')) fail();
  return p;
};
export type StudyPath = ReturnType<typeof parseStudyPath>;
export const parseStudyProtocol = <T, S extends {timeframe_s: string}>(
  parseDataset: (v: unknown) => T, parseSpec: (v: unknown) => S, value: unknown, allowBaseline = false,
) => {
  const [withoutPath, rawBarriers] = split(value, 'path_barriers');
  const {baseline: rawBaseline, ...v} = withoutPath;
  const baseline = 'baseline' in withoutPath ? (allowBaseline ? one(true)(rawBaseline) : fail()) : undefined;
  const path_barriers = rawBarriers === undefined ? undefined : pathBarriers(rawBarriers);
  const p = shape({basis: one('completed-close'), controls_us: array(time, 256), horizons_us: array(positiveTime, 8),
    max_delay_us: time, overlap: one('allow', 'reject'), range,
    series: shape({bars: shape({algorithm: one('completed-agg-bars-v1'), config_id: prefixed('bar-config2'), dataset: parseDataset,
      lag_us: time, timeframe_s: studyTimeframe, quality: shape({profile_id: version,
        spans: array(shape({range, coverage: one('complete', 'unknown', 'excluded'), evidence_id: version}), 4096)})}),
    spec: parseSpec})})(v);
  if (!p.horizons_us.length || p.series.bars.timeframe_s !== p.series.spec.timeframe_s) fail();
  ordered(p.horizons_us); ordered(p.controls_us);
  if (p.controls_us.some(t => BigInt(t) < BigInt(p.range.start_us) || BigInt(t) >= BigInt(p.range.end_us))) fail();
  return {...p, ...(path_barriers === undefined ? {} : {path_barriers}),
    ...(baseline === undefined ? {} : {baseline})};
};
const protocol = (v: unknown) => {
  const p = parseStudyProtocol(dataset, parseSwingSpec, v);
  let input;
  try { input = identity(JSON.parse(p.series.bars.dataset.identity_json)); object(JSON.parse(p.series.bars.dataset.provenance_json)); }
  catch { return fail(); }
  if (input.instrument.asset_class !== 'crypto' || (p.series.bars.dataset.revision_id === 'synthetic-revision-v1' && input.source_profile !== 'synthetic_fixture')) fail();
  const expected = input.source_profile === 'synthetic_fixture' ?
    input.instrument.market === 'spot' ? 'fixture-epoch-us-v1' : 'fixture-epoch-ms-v1' :
    input.instrument.market === 'spot' ? 'binance-spot-date-unit-v1' : 'binance-perp-epoch-ms-v1';
  if (input.time_profile !== expected) fail();
  return p;
};
const endpoint = (v: unknown) => {
  const e = shape({bar_start_us: time, bar_end_us: time, available_at_us: time, price})(v);
  if (BigInt(e.bar_start_us) >= BigInt(e.bar_end_us) || BigInt(e.available_at_us) < BigInt(e.bar_end_us)) fail(); return e;
};
export const parseStudyOutcome = (value: unknown) => {
  const [v, rawPath] = split(value, 'path');
  const path = rawPath === undefined ? undefined : parseStudyPath(rawPath);
  const o = shape({cohort: studyCohort, event_time_us: time, available_at_us: time, horizon_us: positiveTime,
    start: nullable(endpoint), end: nullable(endpoint), return_ratio: nullable(ratio), reason: nullable(reason),
    input_refs: array(shape({start_us: time, end_us: time, available_at_us: time, coverage: one('complete', 'unknown', 'excluded'), reasons: text}), 257)})(v);
  if (BigInt(o.event_time_us) > BigInt(o.available_at_us) ||
    (o.return_ratio === null ? o.reason === null || o.end !== null : o.reason !== null || !o.start || !o.end)) fail();
  if (path !== undefined && (path.reason === null) !== (o.reason === null)) fail();
  return (path === undefined ? o : {...o, path}) as typeof o & {path?: StudyPath};
};
const reasonCounts = (v: unknown, parseCount: typeof count) => {
  const entries = Object.entries(object(v)); if (entries.length > 11) fail();
  return Object.fromEntries(entries.map(([k, n]) => [reason(k), parseCount(n)]));
};
export const parseStudySummary = (v: unknown, parseCount = count) => {
  const count = parseCount;
  const s = shape({cohort: studyCohort, horizon_us: positiveTime, anchors: count, eligible: count, censored: count, excluded: count,
    overlap_rejected: count, mean_denominator: count, mean_return: nullable(ratio), censored_reasons: x => reasonCounts(x, count)})(v);
  if (BigInt(s.eligible) + BigInt(s.censored) !== BigInt(s.anchors) || s.mean_denominator !== s.eligible ||
    (s.mean_return === null) !== (s.eligible === '0') || BigInt(s.excluded) + BigInt(s.overlap_rejected) > BigInt(s.censored)) fail();
  return s;
};
const algorithm = one('completed-close-event-study-v1'), numeric = one('decimal100-half-even-scale12-mean-of-rounded-v1');
const availability = one('latest-final-not-point-in-time');
const output = shape({algorithm, numeric_profile: numeric, protocol_id: prefixed('study-protocol'), input_ref_id: prefixed('study-input'),
  protocol, availability, interpretation: one('descriptive price return, not trade PnL or evidence of edge'),
  outcomes: array(parseStudyOutcome, 2048), summaries: array(v => parseStudySummary(v), 16), result_id: prefixed('study-result')});
const sourceHashes = (v: unknown) => {
  const entries = Object.entries(object(v)); if (!entries.length || entries.length > 32) fail();
  return Object.fromEntries(entries.map(([k, h]) => [pattern(/^(backend\/liqva\/[a-z0-9_/]+\.py|backend\/liqva\/source-qualification-v1\.json|scripts\/event_study_example\.py|pyproject\.toml|requirements\.lock)$/)(k), hash(h)]));
};
const provenance = (v: unknown) => {
  const fields = {synthetic: bool, application_version: version, kernel_version: algorithm, python: text, platform: text,
    source_hashes: sourceHashes, dependency_lock_sha256: hash,
    quality_spec: one('declared-input-refs; synthetic-only, not historical qualification', 'built-in-study-executor-v1; pinned-input-evidence; latest-final-not-PIT'),
    calendar_cost_engine: one('not-applicable: crypto descriptive price labels'),
    reproduction: one('retained-built-in-source-and-lock; environment/data not bundled')};
  const raw = object(v);
  return 'executor' in raw ? shape({...fields, executor: one('built-in-study-executor-v1'), prepared_input_sha256: hash, prepared_bars_sha256: hash})(v) : shape(fields)(v);
};
const record = shape({id: uuid, format: one('1'), created_us: time, parent_id: nullable(uuid),
  result_id: prefixed('study-result'), manifest_sha256: hash, output_sha256: hash, source_sha256: hash});
const manifest = shape({format: one('completed-study-history-v1', 'completed-study-history-v2'), run_id: uuid, created_us: time, parent_run_id: nullable(uuid),
  result_id: prefixed('study-result'), output_sha256: hash, source_sha256: hash, algorithm, numeric_profile: numeric,
  protocol_id: prefixed('study-protocol'), input_ref_id: prefixed('study-input'), protocol, availability, provenance});
const envelope = (v: unknown) => shape({data: (x: unknown) => x,
  meta: shape({request_id: uuid, series_id: one(null), revision_id: one(null), config_hash: one(null), next_cursor: one(null), truncated: one(false), quality_summary: one(null)})})(v).data;
export type StudyRecord = ReturnType<typeof record>;
export type StudyResult = {record: StudyRecord; manifest: ReturnType<typeof manifest>; output: ReturnType<typeof output>};
export type StudyAvailability = ReturnType<typeof parseAvailability>;
export function parseAvailability(v: unknown) {
  const {quality_sha256,quality_scope,...base}=object(envelope(v));
  return {...shape({available: one(false), reason: one('native_store_unconfigured', 'native_coverage_unknown'), native_research_ready: one(false),
    revision_id: one(null), manifest_sha256: one(null), executor: one('built-in-study-executor-v1')})(base),
    quality_sha256:quality_sha256===undefined?null:one(null)(quality_sha256),quality_scope:quality_scope===undefined?null:one(null)(quality_scope)};
}
/** Newest first; equal times are ordered by id. The cursor row itself never comes back. */
export function checkHistoryOrder(rows: {id: string; parent_id: string | null; created_us: string}[], after: string | null) {
  for (const [i, row] of rows.entries()) {
    const next = rows[i + 1];
    if (row.id === after || row.id === row.parent_id) fail();
    if (next && (BigInt(next.created_us) > BigInt(row.created_us) ||
      next.created_us === row.created_us && next.id >= row.id)) fail();
  }
}
export function parseHistory(v: unknown, after: string | null = null, limit = 25): StudyRecord[] {
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) fail(); if (after !== null) uuid(after);
  const rows = array(record, limit)(envelope(v)); checkHistoryOrder(rows, after); return rows;
}
export function parseResult(v: unknown, id: string): StudyResult {
  if (new TextEncoder().encode(JSON.stringify(v)).length > 4 * 1024 * 1024) fail();
  uuid(id); const result = shape({record, manifest, output})(envelope(v)), r = result.record, m = result.manifest, o = result.output;
  if (r.id !== id || r.id === r.parent_id || m.run_id !== id || m.created_us !== r.created_us || m.parent_run_id !== r.parent_id ||
    m.result_id !== r.result_id || o.result_id !== r.result_id || m.source_sha256 !== r.source_sha256 || m.output_sha256 !== r.output_sha256 ||
    m.protocol_id !== o.protocol_id || m.input_ref_id !== o.input_ref_id || JSON.stringify(m.protocol) !== JSON.stringify(o.protocol)) fail();
  const input=o.protocol.series.bars.dataset,inputProvenance=object(JSON.parse(input.provenance_json));
  let synthetic=JSON.parse(input.identity_json).source_profile === 'synthetic_fixture';
  if('source_qualification' in inputProvenance){
    const proof=object(inputProvenance.source_qualification),record=object(proof.record),binding=object(record.binding);
    one('published-source-complete')(proof.scope);hash(proof.record_sha256);
    // Older saved results retained query admission in this object. New refs are stable.
    if('quality_sha256' in proof||'range' in proof){hash(proof.quality_sha256);range(proof.range);}
    one('provider-source','synthetic-fixture')(record.witness);one('published-source-complete-v1')(record.rule);
    if(binding.series_id!==input.series_id||binding.revision_id!==input.revision_id||binding.manifest_sha256!==input.manifest_sha256||
      o.protocol.series.bars.quality.profile_id!=='published-source-complete-v1')fail();
    synthetic ||= record.witness==='synthetic-fixture';
  }else if(o.protocol.series.bars.quality.profile_id==='published-source-complete-v1')fail();
  if (m.provenance.synthetic !== synthetic ||
    m.provenance.source_hashes['requirements.lock'] !== m.provenance.dependency_lock_sha256) fail();
  const keys = new Set<string>();
  for (const s of o.summaries) {
    const key = s.cohort + s.horizon_us; if (s.cohort === 'baseline' || keys.has(key) || !o.protocol.horizons_us.includes(s.horizon_us)) fail(); keys.add(key);
  }
  if (keys.size !== o.protocol.horizons_us.length * 2 || o.outcomes.some(row => !keys.has(row.cohort + row.horizon_us))) fail();
  return result;
}
const get = (path: string, signal?: AbortSignal) => request('/research' + path, signal, undefined, undefined, 'v2');
export async function researchAvailability(signal?: AbortSignal) { return parseAvailability(await get('/availability', signal)); }
export async function researchHistory(after: string | null, signal?: AbortSignal) {
  if (after !== null) uuid(after);
  return parseHistory(await get('/history?' + new URLSearchParams({limit: '25', ...(after === null ? {} : {after})}), signal), after);
}
export async function researchResult(id: string, signal?: AbortSignal) { uuid(id); return parseResult(await get('/history/' + id, signal), id); }
