import { integer, object, request } from './client';
import { array, hash, nativeInstrumentId, nativeSeriesId, one, pattern, shape, uuid } from './native';
import { parseStudyOutcome, parseStudyProtocol, parseStudySummary } from './research';
import { parseJobData, parseStudyBody, unwrapStudy, type StudyBody } from './studyJobs';

export const MAX_STUDY_BARS = 20_480;
const MAX_OUTCOMES = 4096;
const MAX_PAGE_BYTES = 256 * 1024;
const MAX_LINE_BYTES = 64 * 1024;
const fail = (): never => { throw Error('invalid_response'); };
const nullable = <T>(parse: (v: unknown) => T) => (v: unknown) => v === null ? null : parse(v);
const bounded = (max: number) => (v: unknown) =>
  typeof v === 'number' && Number.isInteger(v) && v >= 0 && v <= max ? v : fail();
const time = (v: unknown) => {
  const s = integer(v);
  return BigInt(s) <= 4102444800000000n ? s : fail();
};
const protocolId = pattern(/^study-protocol_[0-9a-f]{64}$/);
const inputId = pattern(/^study-input_[0-9a-f]{64}$/);
const artifactId = pattern(/^streamed-study-artifact-v1_[0-9a-f]{64}$/);
const mode = one('native', 'synthetic');

export const streamedBody = (v: unknown) => parseStudyBody(v, MAX_STUDY_BARS);
export const proofRefs = { protocol_id: protocolId, input_ref_id: inputId, source_record_sha256: hash };
export const parseProofRefs = shape(proofRefs);
export type StudyProofRefs = ReturnType<typeof parseProofRefs>;
const preflightCommon = {
  mode: one('native'),
  availability: one('latest-final-not-point-in-time'),
  max_bars: (v: unknown) => v === MAX_STUDY_BARS ? MAX_STUDY_BARS : fail(),
};
export function parseStreamedPreflight(value: unknown) {
  const data = object(unwrapStudy(value));
  if (data.available === true) return shape({
    ...preflightCommon, available: one(true), reason: one(null), quality_scope: one('published-source-complete'),
    quality_sha256: hash, ...proofRefs,
  })(data);
  return shape({
    ...preflightCommon, available: one(false), quality_scope: one(null), quality_sha256: one(null),
    protocol_id: one(null), input_ref_id: one(null), source_record_sha256: one(null),
    reason: pattern(/^[a-z][a-z_]{0,127}$/),
  })(data);
}

export function parseStreamedJob(value: unknown, id?: string) {
  const {mode: kind, ...data} = object(unwrapStudy(value));
  const job = parseJobData(data, id);
  const stages = job.state === 'running' ? ['running', 'preparing', 'worker', 'validating'] : [job.state];
  if (!stages.includes(job.stage)) fail();
  return {...job, mode: mode(kind)};
}

const record = shape({
  id: uuid, created_us: time, parent_id: nullable(uuid), mode, artifact_id: artifactId,
  artifact_manifest_sha256: hash, artifact_content_sha256: hash,
});
export function parseStreamedHistory(value: unknown, after: string | null, limit: number) {
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) fail();
  let previous = after === null ? '' : uuid(after);
  const page = shape({runs: array(record, limit), next_after: nullable(uuid)})(unwrapStudy(value));
  for (const row of page.runs) {
    if (row.id <= previous || row.id === row.parent_id) fail();
    previous = row.id;
  }
  if (page.next_after !== (page.runs.length === limit ? previous : null)) fail();
  return page;
}

const fixtureRevision = one('streamed-study-fixture-v1', 'streamed-worker-fixture-v1');
const instrument = shape({
  symbol: one('BTCUSDT', 'ETHUSDT', 'SOLUSDT'), venue: one('binance'), market: one('spot', 'usd_m_perpetual'),
});
const dataset = (native: boolean) => shape({
  instrument_id: nativeInstrumentId, series_id: nativeSeriesId, revision_id: native ? uuid : fixtureRevision,
  manifest_sha256: hash, pin_id: nullable(uuid), instrument,
});
export function parseStreamedDetail(value: unknown, id: string) {
  const data = object(unwrapStudy(value));
  const run = record(data.record);
  const native = run.mode === 'native';
  const detail = shape({
    record, protocol: v => parseStudyProtocol(dataset(native), v), protocol_id: protocolId, input_ref_id: inputId,
    outcome_count: bounded(MAX_OUTCOMES), summaries: array(v => parseStudySummary(v, count => String(bounded(1024)(count))), 16),
    algorithm: one('completed-close-event-study-v1'), numeric_profile: one('decimal100-half-even-scale12-mean-of-rounded-v1'),
    interpretation: one('descriptive-price-return'), availability: native ? one('latest-final-not-point-in-time') : one('synthetic'),
    executor: native ? one('built-in-native-streamed-study-executor-v1') : one(null, 'built-in-streamed-study-executor-v1'),
    quality_scope: native ? one('published-source-complete') : one('synthetic-fixture'),
    source_record_sha256: native ? hash : one(null), prepared_bars_sha256: native ? hash : nullable(hash),
  })(data);
  if (run.id !== uuid(id) || run.parent_id === run.id) fail();
  const {range, series, controls_us, horizons_us, max_delay_us, overlap} = detail.protocol;
  const {bars, spec} = series;
  if (native) {
    streamedBody({...range, series_id: bars.dataset.series_id, revision_id: bars.dataset.revision_id,
      manifest_sha256: bars.dataset.manifest_sha256, timeframe_s: bars.timeframe_s, left: spec.left,
      right: spec.right, side: spec.side, horizons_us, controls_us, max_delay_us, overlap});
    const spans = bars.quality.spans;
    const coversRange = spans.some(span => span.coverage === 'complete' &&
      BigInt(span.range.start_us) <= BigInt(range.start_us) && BigInt(span.range.end_us) >= BigInt(range.end_us));
    if (bars.lag_us !== '0' || bars.quality.profile_id !== 'published-source-complete-v1' || !coversRange ||
      spans.some(span => span.evidence_id !== detail.source_record_sha256 || (span.coverage !== 'complete' &&
        BigInt(span.range.start_us) < BigInt(range.end_us) && BigInt(span.range.end_us) > BigInt(range.start_us)))) fail();
  } else if (bars.quality.profile_id !== bars.dataset.revision_id) fail();
  const cells = new Set<string>();
  let total = 0;
  for (const s of detail.summaries) {
    const key = s.cohort + s.horizon_us;
    if (cells.has(key) || !horizons_us.includes(s.horizon_us)) fail();
    if (s.cohort === 'control' && Number(s.anchors) !== controls_us.length) fail();
    if (Object.values(s.censored_reasons).reduce((sum, n) => sum + Number(n), 0) !== Number(s.censored)) fail();
    cells.add(key);
    total += Number(s.anchors);
  }
  if (cells.size !== horizons_us.length * 2 || total !== detail.outcome_count) fail();
  return detail;
}
export type StreamedDetail = ReturnType<typeof parseStreamedDetail>;

function cursorOffset(cursor: string, artifact: string) {
  const [id, offset] = pattern(/^streamed-study-artifact-v1_[0-9a-f]{64}:(0|[1-9][0-9]{0,3})$/)(cursor).split(':');
  if (id !== artifact || Number(offset) > MAX_OUTCOMES) fail();
  return Number(offset);
}
export function parseOutcomePage(value: unknown, detail: StreamedDetail, cursor: string | null, limit: number) {
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) fail();
  const artifact = detail.record.artifact_id;
  const offset = cursor === null ? 0 : cursorOffset(cursor, artifact);
  const page = shape({
    artifact_id: artifactId, outcome_count: bounded(MAX_OUTCOMES), offset: bounded(MAX_OUTCOMES),
    rows: array(parseStudyOutcome, limit), next_cursor: nullable(pattern(/^[a-z0-9_:-]{1,128}$/)),
    content_bytes: bounded(MAX_PAGE_BYTES),
  })(unwrapStudy(value));
  const end = offset + page.rows.length;
  const next = end < page.outcome_count ? artifact + ':' + end : null;
  if (page.artifact_id !== artifact || page.outcome_count !== detail.outcome_count || page.offset !== offset ||
    end > page.outcome_count || page.next_cursor !== next || (!page.rows.length && (cursor !== null || end < page.outcome_count))) fail();
  const {range, horizons_us, controls_us, series: {spec}} = detail.protocol;
  let bytes = 0;
  const keys = new Set<string>();
  for (const row of page.rows) {
    const key = [row.cohort, row.event_time_us, row.horizon_us].join(':');
    if (keys.has(key) || !horizons_us.includes(row.horizon_us) || BigInt(row.available_at_us) < BigInt(range.start_us) ||
      BigInt(row.available_at_us) >= BigInt(range.end_us)) fail();
    if (row.cohort === 'control' ? row.event_time_us !== row.available_at_us ||
      !controls_us.includes(row.event_time_us) || row.input_refs.length !== 0 :
      row.input_refs.length !== Number(spec.left) + Number(spec.right) + 1) fail();
    keys.add(key);
    // The retained canonical JSONL uses ASCII escapes and one LF per row.
    const length = JSON.stringify(row).replace(/[^\x20-\x7e]/g, '\\u0000').length + 1;
    if (length > MAX_LINE_BYTES) fail();
    bytes += length;
  }
  if (page.content_bytes !== bytes) fail();
  return page;
}

const send = (path: string, signal: AbortSignal, body?: object, key?: string) =>
  request('/research/streamed' + path, signal, body, key, 'v2');
export async function streamedPreflight(body: StudyBody, signal: AbortSignal) {
  const parsed = streamedBody(body);
  const value = parseStreamedPreflight(await send('/preflight', signal, parsed));
  if (value.available && parsed.quality_sha256 !== undefined && value.quality_sha256 !== parsed.quality_sha256) fail();
  return value;
}
export async function streamedStart(body: StudyBody, key: string, signal: AbortSignal) {
  const parsed = streamedBody(body);
  hash(parsed.quality_sha256);
  const job = parseStreamedJob(await send('/jobs', signal, parsed, uuid(key)));
  if (job.mode !== 'native') fail();
  return job;
}
export async function streamedStatus(id: string, signal: AbortSignal) {
  return parseStreamedJob(await send('/jobs/' + uuid(id), signal), id);
}
export async function streamedCancel(id: string, signal: AbortSignal) {
  return parseStreamedJob(await send('/jobs/' + uuid(id) + '/cancel', signal, {}), id);
}
export async function streamedHistory(after: string | null, signal: AbortSignal) {
  const params = new URLSearchParams({limit: '25', ...(after === null ? {} : {after: uuid(after)})});
  return parseStreamedHistory(await send('/history?' + params, signal), after, 25);
}
export async function streamedDetail(id: string, signal: AbortSignal) {
  return parseStreamedDetail(await send('/history/' + uuid(id), signal), id);
}
export async function streamedOutcomes(detail: StreamedDetail, cursor: string | null, limit: number, signal: AbortSignal) {
  if (cursor !== null) cursorOffset(cursor, detail.record.artifact_id);
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) fail();
  const params = new URLSearchParams({limit: String(limit), ...(cursor === null ? {} : {cursor})});
  return parseOutcomePage(await send('/history/' + detail.record.id + '/outcomes?' + params, signal), detail, cursor, limit);
}
