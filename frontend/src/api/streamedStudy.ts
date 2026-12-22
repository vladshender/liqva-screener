import { integer, object, request, text } from './client';
import { array, hash, nativeInstrumentId, nativeSeriesId, one, pattern, shape, uuid } from './native';
import { checkHistoryOrder, parseSwingSpec, parseStudyOutcome, parseStudyProtocol, parseStudySummary, studyCohort, studyTimeframe } from './research';
import { parseStreamedSpec, specRule, type StreamedSpec } from './studyRules';
import { parseFvgStudyBody, parseFxStudyBody, parseJobData, parseStudyBody, unwrapStudy } from './studyJobs';

import { fxFamily, fxInstrument, fxSeriesRef, parseFxProfile } from './fxSeries';
import { FX_LEGACY_LAG, fxEdges, fxReleaseTimes } from './fxGrid';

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

export function streamedBody(v: unknown) {
  const raw = object(v);
  if ('series_family' in raw) {
    const {series_family, baseline, ...base} = raw;
    return {...parseFxStudyBody(base, 'rule' in base), series_family: fxFamily(series_family),
      ...('baseline' in raw ? {baseline: one(true)(baseline)} : {})};
  }
  const {baseline, ...base} = raw;
  const body = 'rule' in base ? parseFvgStudyBody(base, MAX_STUDY_BARS) : parseStudyBody(base, MAX_STUDY_BARS, true);
  return {...body, ...('baseline' in raw ? {baseline: one(true)(baseline)} : {})};
}
export type StreamedBody = ReturnType<typeof streamedBody>;
export const proofRefs = { protocol_id: protocolId, input_ref_id: inputId, source_record_sha256: hash };
export const parseProofRefs = shape(proofRefs);
export const parseFxProofRefs = shape({...proofRefs, source_record_sha256: one(null)});
export type StudyProofRefs = ReturnType<typeof parseProofRefs>;
const preflightCommon = {
  mode: one('native'),
  availability: one('latest-final-not-point-in-time'),
  max_bars: (v: unknown) => v === MAX_STUDY_BARS ? MAX_STUDY_BARS : fail(),
  message: one(null),
  fx_evidence: one(null),
};
export function parseStreamedPreflight(value: unknown, fxRequest?: boolean) {
  const data = object(unwrapStudy(value));
  if (data.quality_scope === FX_SCOPE) return parseFxPreflight(data);
  if (data.available === false && typeof data.message === 'string' &&
    (fxRequest === true || (fxRequest === undefined && typeof data.reason === 'string' && data.reason.startsWith('fx_')))) {
    return parseFxRefusal(data);
  }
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

const FX_SCOPE = 'fx-session-bar-coverage';
const FX_AVAILABILITY = 'fx-completed-bars-with-release-lag';
const FX_QUALITY = 'fx-study-bar-admission-v1';
const FX_RELEASE = 'fx-monotone-bar-release-v1';
const evidenceRange = {
  ...fxSeriesRef, start_us: time, end_us: time, timeframe_s: studyTimeframe,
};
const fxEvidenceFields = {
    ...evidenceRange, family: fxFamily,
    gap_rule: one('fx-gap-rule-v1'), market_calendar: one('fx-market-calendar-v1'),
    study_policy: one(FX_QUALITY), profile: (p: unknown) => p,
    session_bars: bounded(MAX_STUDY_BARS), usable_bars: bounded(MAX_STUDY_BARS),
    partial_bars: bounded(MAX_STUDY_BARS), gap_affected_detection_windows: bounded(MAX_STUDY_BARS),
};
const parseFxEvidence = (v: unknown) => {
  const evidence = 'release_policy' in object(v)
    ? shape({...fxEvidenceFields, release_policy: one(FX_RELEASE)})(v)
    : shape({...fxEvidenceFields, release_lag_us: one(FX_LEGACY_LAG)})(v);
  const {session_bars: session, usable_bars: usable, partial_bars: partial} = evidence;
  if (session === 0 || partial > usable || usable > session || 100 * usable < 90 * session ||
    BigInt(evidence.start_us) >= BigInt(evidence.end_us)) fail();
  return {...evidence, profile: parseFxProfile(evidence.profile, evidence.family)};
};
export type FxEvidence = ReturnType<typeof parseFxEvidence>;
function parseFxPreflight(data: unknown) {
  return shape({...preflightCommon, available: one(true), reason: one(null), quality_scope: one(FX_SCOPE),
    availability: one(FX_AVAILABILITY), quality_sha256: hash, ...proofRefs, source_record_sha256: one(null),
    fx_evidence: parseFxEvidence,
  })(data);
}
function parseFxRefusal(data: unknown) {
  return shape({...preflightCommon, available: one(false), quality_scope: one(null), quality_sha256: one(null),
    protocol_id: one(null), input_ref_id: one(null), source_record_sha256: one(null),
    reason: pattern(/^[a-z][a-z_]{0,127}$/), message: v => {
      const message = text(v);
      return message.trim() && message.length <= 512 ? message : fail();
    },
  })(data);
}
function fxEvidenceMatches(evidence: FxEvidence, body: StreamedBody) {
  const fields: Record<string, unknown> = body;
  return evidence.family === fields.series_family &&
    Object.keys(evidenceRange).every(key => evidence[key as keyof typeof evidenceRange] === fields[key]);
}

export function parseStreamedJob(value: unknown, id?: string) {
  const {mode: kind, ...data} = object(unwrapStudy(value));
  const job = parseJobData(data, id);
  const stages = job.state === 'running' ? ['running', 'preparing', 'worker', 'validating'] : [job.state];
  if (!stages.includes(job.stage)) fail();
  return {...job, mode: mode(kind)};
}

const summary = shape({
  market: one('fx', 'crypto'),
  symbol: pattern(/^[A-Z]{6,12}$/),
  instrument_market: one('forex', 'spot', 'usd_m_perpetual'),
  timeframe_s: integer,
  series_family: nullable(one('fx-ticks-bid-v1', 'fx-m1-bid-v1')),
  rule: one('high', 'low', 'bullish', 'bearish'), start_us: time, end_us: time, horizons_us: array(time, 8),
});
const record = shape({
  id: uuid, created_us: time, parent_id: nullable(uuid), mode, artifact_id: artifactId,
  artifact_manifest_sha256: hash, artifact_content_sha256: hash,
  summary: nullable(value => {
    const parsed = summary(value);
    const fx = parsed.market === 'fx';
    if (fx !== (parsed.series_family !== null) || fx !== (parsed.instrument_market === 'forex')) fail();
    if (BigInt(parsed.start_us) >= BigInt(parsed.end_us) || !parsed.horizons_us.length ||
      parsed.horizons_us.some((us, i) => BigInt(us) <= BigInt(i ? parsed.horizons_us[i - 1] : 0))) fail();
    return parsed;
  }),
});
// The history line must describe the very run its details show.
function summaryMatches(run: ReturnType<typeof record>, family: string | null, {range, horizons_us, series: {bars, spec}}: {
  range: {start_us: string; end_us: string}; horizons_us: string[];
  series: {spec: StreamedSpec; bars: {timeframe_s: string; dataset: {instrument: {symbol: string; market: string}}}};
}) {
  const {summary} = run;
  if (summary === null) return true;
  const {symbol, market} = bars.dataset.instrument;
  return run.mode === 'native' && summary.series_family === family && summary.symbol === symbol &&
    summary.instrument_market === market && summary.timeframe_s === bars.timeframe_s &&
    summary.rule === specRule(spec).choice(spec) &&
    summary.start_us === range.start_us && summary.end_us === range.end_us &&
    JSON.stringify(summary.horizons_us) === JSON.stringify(horizons_us);
}
export function parseStreamedHistory(value: unknown, after: string | null, limit: number) {
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) fail();
  if (after !== null) uuid(after);
  const page = shape({runs: array(record, limit), next_after: nullable(uuid)})(unwrapStudy(value));
  checkHistoryOrder(page.runs, after);
  if (page.next_after !== (page.runs.length === limit ? page.runs[limit - 1].id : null)) fail();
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
export function matchesStudyRule(body: StreamedBody, spec: StreamedSpec): boolean {
  const fields: Record<string, unknown> = body;
  return spec.timeframe_s === body.timeframe_s &&
    Object.entries(specRule(spec).body(spec)).every(([key, value]) => fields[key] === value);
}

// Same availability grid and integer slot selection as domain/study_baseline.py.
function baselineTimes(protocol: ReturnType<typeof parseCryptoStreamedDetail>['protocol']): string[] {
  if (!protocol.baseline) return [];
  const {range, horizons_us, max_delay_us, series: {bars}} = protocol;
  const step = BigInt(bars.timeframe_s) * 1_000_000n;
  const lag = BigInt(bars.lag_us);
  const window = BigInt(horizons_us[horizons_us.length - 1]) + 2n * BigInt(max_delay_us);
  const first = ((BigInt(range.start_us) + step - 1n) / step + 1n) * step + lag;
  const cutoff = BigInt(range.end_us) - 1n - window;
  if (cutoff < first) return [];
  const steps = (cutoff - first) / step;
  const spacing = (window + step - 1n) / step + 1n;
  const count = Math.min(256, Math.floor(MAX_OUTCOMES / (4 * horizons_us.length)), Number(1n + steps / spacing));
  if (count === 1) return [String(first)];
  return Array.from({length: count}, (_, i) => String(first + BigInt(i) * steps / BigInt(count - 1) * step));
}

function parseCryptoStreamedDetail(value: unknown, id: string) {
  const data = object(unwrapStudy(value));
  const run = record(data.record);
  const native = run.mode === 'native';
  const detail = shape({
    record, protocol: v => parseStudyProtocol<ReturnType<ReturnType<typeof dataset>>, StreamedSpec>(dataset(native), native ? parseStreamedSpec : parseSwingSpec, v, native),
    protocol_id: protocolId, input_ref_id: inputId,
    outcome_count: bounded(MAX_OUTCOMES), summaries: array(v => parseStudySummary(v, count => String(bounded(1024)(count))), 24),
    algorithm: one('completed-close-event-study-v1'), numeric_profile: one('decimal100-half-even-scale12-mean-of-rounded-v1'),
    interpretation: one('descriptive-price-return'), availability: native ? one('latest-final-not-point-in-time') : one('synthetic'),
    executor: native ? one('built-in-native-streamed-study-executor-v1') : one(null, 'built-in-streamed-study-executor-v1'),
    quality_scope: native ? one('published-source-complete') : one('synthetic-fixture'),
    source_record_sha256: native ? hash : one(null), prepared_bars_sha256: native ? hash : nullable(hash),
    fx_evidence: one(null),
  })(data);
  if (run.id !== uuid(id) || run.parent_id === run.id || !summaryMatches(run, null, detail.protocol)) fail();
  const {range, series, controls_us, horizons_us, max_delay_us, overlap, baseline, path_barriers} = detail.protocol;
  const {bars, spec} = series;
  if (path_barriers !== undefined && !native) fail();
  const path = path_barriers === undefined ? {} : {path: Object.fromEntries(
    Object.entries(path_barriers).filter(([, bps]) => bps !== null))};
  if (native) {
    const rule = specRule(spec).body(spec);
    streamedBody({...range, series_id: bars.dataset.series_id, revision_id: bars.dataset.revision_id,
      manifest_sha256: bars.dataset.manifest_sha256, timeframe_s: bars.timeframe_s, ...rule,
      horizons_us, controls_us, max_delay_us, overlap, ...path, ...(baseline ? {baseline} : {})});
    const spans = bars.quality.spans;
    const coversRange = spans.some(span => span.coverage === 'complete' &&
      BigInt(span.range.start_us) <= BigInt(range.start_us) && BigInt(span.range.end_us) >= BigInt(range.end_us));
    if (bars.lag_us !== '0' || bars.quality.profile_id !== 'published-source-complete-v1' || !coversRange ||
      spans.some(span => span.evidence_id !== detail.source_record_sha256 || (span.coverage !== 'complete' &&
        BigInt(span.range.start_us) < BigInt(range.end_us) && BigInt(span.range.end_us) > BigInt(range.start_us)))) fail();
  } else if (bars.quality.profile_id !== bars.dataset.revision_id) fail();
  const cells = new Set<string>();
  const baselineCount = baselineTimes(detail.protocol).length;
  let total = 0;
  for (const s of detail.summaries) {
    const key = s.cohort + s.horizon_us;
    if (cells.has(key) || !horizons_us.includes(s.horizon_us)) fail();
    if (s.cohort === 'control' && Number(s.anchors) !== controls_us.length) fail();
    if (s.cohort === 'baseline' && (!baseline || Number(s.anchors) !== baselineCount)) fail();
    if (Object.values(s.censored_reasons).reduce((sum, n) => sum + Number(n), 0) !== Number(s.censored)) fail();
    cells.add(key);
    total += Number(s.anchors);
  }
  if (cells.size !== horizons_us.length * (baseline ? 3 : 2) || total !== detail.outcome_count) fail();
  return detail;
}
export function parseStreamedDetail(value: unknown, id: string) {
  const data = object(unwrapStudy(value));
  return data.quality_scope === FX_SCOPE ? parseFxDetail(data, id) : parseCryptoStreamedDetail(value, id);
}
export type StreamedDetail = ReturnType<typeof parseStreamedDetail>;

const fxDataset = shape({...fxSeriesRef, instrument_id: nativeInstrumentId, pin_id: one(null), instrument: fxInstrument});
function fxProtocol(v: unknown) {
  const {fx_release_delays: raw, ...rest} = object(v);
  const protocol = parseStudyProtocol(fxDataset, parseStreamedSpec, rest, true);
  const fx_release_delays = raw === undefined ? undefined : array((value: unknown): [string, string] => {
    if (!Array.isArray(value) || value.length !== 2) return fail();
    return [time(value[0]), time(value[1])];
  }, MAX_STUDY_BARS)(raw);
  return {...protocol, ...(fx_release_delays === undefined ? {} : {fx_release_delays})};
}
function fxProtocolEdges(protocol: ReturnType<typeof fxProtocol>) {
  return fxEdges({start: BigInt(protocol.range.start_us), end: BigInt(protocol.range.end_us)},
    protocol.series.bars.timeframe_s);
}

function fxBaselineTimes(protocol: ReturnType<typeof fxProtocol>, edges: bigint[], releases: bigint[]): string[] {
  if (!protocol.baseline) return [];
  const {series: {bars}, horizons_us, max_delay_us} = protocol;
  const closed = bars.quality.spans.filter(s => s.coverage === 'excluded');
  const step = BigInt(bars.timeframe_s) * 1_000_000n;
  const window = BigInt(horizons_us.at(-1)!) + 2n * BigInt(max_delay_us);
  const slots: bigint[] = [];
  let span = 0;
  for (let i = 1; i < edges.length; i++) {
    const close = releases[i - 1];
    if (close + window >= edges.at(-1)!) break;
    while (span < closed.length && BigInt(closed[span].range.end_us) <= edges[i - 1]) span++;
    if (span < closed.length && BigInt(closed[span].range.start_us) <= edges[i - 1]) continue;
    if (!slots.length || close >= slots.at(-1)! + window + step) slots.push(close);
  }
  const capacity = Math.min(256, Math.floor(MAX_OUTCOMES / (4 * horizons_us.length)));
  if (slots.length <= capacity) return slots.map(String);
  return Array.from({length: capacity}, (_, i) =>
    String(slots[Math.floor(i * (slots.length - 1) / (capacity - 1))]));
}

function parseFxDetail(data: unknown, id: string) {
  const detail = shape({
    record, protocol: fxProtocol, protocol_id: protocolId, input_ref_id: inputId,
    outcome_count: bounded(MAX_OUTCOMES), summaries: array(v => parseStudySummary(v, count => String(bounded(1024)(count))), 24),
    algorithm: one('completed-close-event-study-v1'), numeric_profile: one('decimal100-half-even-scale12-mean-of-rounded-v1'),
    interpretation: one('descriptive-price-return'), availability: one(FX_AVAILABILITY),
    executor: one('built-in-native-streamed-study-executor-v1'), quality_scope: one(FX_SCOPE),
    source_record_sha256: one(null), prepared_bars_sha256: hash, fx_evidence: parseFxEvidence,
  })(data);
  const {record: run, protocol, fx_evidence: evidence} = detail;
  const {range, series: {bars, spec}, controls_us, horizons_us, max_delay_us, overlap, baseline, path_barriers} = protocol;
  const {dataset} = bars;
  const variable = 'release_policy' in evidence;
  if (variable !== (protocol.fx_release_delays !== undefined) || bars.lag_us !== (variable ? '0' : FX_LEGACY_LAG) ||
    run.id !== uuid(id) || run.parent_id === run.id || run.mode !== 'native' ||
    bars.quality.profile_id !== FX_QUALITY || evidence.profile.symbol !== dataset.instrument.symbol) fail();
  if (!summaryMatches(run, evidence.family, protocol)) fail();
  const path = path_barriers === undefined ? {} : {path: Object.fromEntries(
    Object.entries(path_barriers).filter(([, bps]) => bps !== null))};
  const body = streamedBody({...range, series_id: dataset.series_id, revision_id: dataset.revision_id,
    manifest_sha256: dataset.manifest_sha256, series_family: evidence.family, timeframe_s: bars.timeframe_s,
    ...specRule(spec).body(spec), controls_us, horizons_us, max_delay_us, overlap, ...path, ...(baseline ? {baseline} : {})});
  if (!fxEvidenceMatches(evidence, body)) fail();
  const edges = fxProtocolEdges(protocol);
  const releases = fxReleaseTimes(edges, bars.lag_us, protocol.fx_release_delays);
  const edgeIndices = new Map(edges.map((edge, index) => [edge, index]));
  let previous = 0, usable = 0, closed = 0;
  for (const span of bars.quality.spans) {
    const start = edgeIndices.get(BigInt(span.range.start_us));
    const end = edgeIndices.get(BigInt(span.range.end_us));
    if (start === undefined || end === undefined || start < previous ||
      span.coverage === 'unknown' || span.evidence_id !== FX_QUALITY) return fail();
    previous = end;
    if (span.coverage === 'complete') usable += end - start;
    else closed += end - start;
  }
  if (usable !== evidence.usable_bars || evidence.session_bars + closed !== edges.length - 1 ||
    evidence.gap_affected_detection_windows >= edges.length) fail();
  const baselineCount = fxBaselineTimes(protocol, edges, releases).length;
  const cells = new Set<string>();
  let total = 0;
  for (const s of detail.summaries) {
    const key = s.cohort + s.horizon_us;
    if (cells.has(key) || !horizons_us.includes(s.horizon_us) ||
      (s.cohort === 'control' && Number(s.anchors) !== controls_us.length) ||
      (s.cohort === 'baseline' && (!baseline || Number(s.anchors) !== baselineCount)) ||
      Object.values(s.censored_reasons).reduce((sum, n) => sum + Number(n), 0) !== Number(s.censored)) fail();
    cells.add(key);
    total += Number(s.anchors);
  }
  if (cells.size !== horizons_us.length * (baseline ? 3 : 2) || total !== detail.outcome_count) fail();
  return detail;
}

const statisticRatio = pattern(/^-?(0|[1-9][0-9]{0,37})\.[0-9]{12}$/);
const evidenceFlag = (v: unknown) => typeof v === 'boolean' ? v : fail();
const trialCount = nullable((v: unknown) => bounded(512)(v) || fail());
const validInterval = (low: string | null, high: string | null, absent: boolean) => {
  if (absent) return low === null && high === null;
  return low !== null && high !== null && BigInt(low.replace('.', '')) <= BigInt(high.replace('.', ''));
};
const signShare = shape({count: bounded(1024), share: nullable(pattern(/^(0\.[0-9]{12}|1\.000000000000)$/))});
const statisticsCell = shape({
  cohort: studyCohort, horizon_us: time,
  anchors: bounded(1024), eligible: bounded(1024), censored: bounded(1024), excluded: bounded(1024),
  overlap_rejected: bounded(1024), positive: signShare, negative: signShare, zero: signShare,
  mean_return: nullable(statisticRatio), minimum_return: nullable(statisticRatio), maximum_return: nullable(statisticRatio),
  p25_return: nullable(statisticRatio), median_return: nullable(statisticRatio), p75_return: nullable(statisticRatio),
  independent_clusters: bounded(1024), mean_ci_low: nullable(statisticRatio), mean_ci_high: nullable(statisticRatio),
  insufficient_evidence: evidenceFlag,
});
const statisticsDifference = {
  horizon_us: time, event_eligible: bounded(1024), mean_difference: statisticRatio,
  difference_ci_low: nullable(statisticRatio), difference_ci_high: nullable(statisticRatio),
  difference_ci_reason: nullable(one('insufficient_clusters', 'resample_missing_cohort')),
  insufficient_evidence: evidenceFlag,
};
const controlComparison = shape({...statisticsDifference, control_eligible: bounded(1024)});
const baselineComparison = shape({...statisticsDifference, comparison_cohort: one('baseline'), baseline_eligible: bounded(1024)});
export function parseStreamedStatistics(value: unknown, detail: StreamedDetail) {
  const data = shape({
    record, profile: one('streamed-study-descriptive-v1'), outcome_count: bounded(MAX_OUTCOMES),
    statistics_profile: one('cluster-bootstrap-2000-p2.5-p97.5-min30-v1'),
    trial_status: one('exploratory'), trials_in_snapshot: trialCount, trial_rank: trialCount, trials_on_revision: trialCount,
    cells: array(statisticsCell, 24),
    comparisons: array(v => 'comparison_cohort' in object(v) ? baselineComparison(v) : controlComparison(v), 16),
  })(unwrapStudy(value));
  const run = detail.record;
  if (data.record.id !== run.id || data.record.artifact_id !== run.artifact_id || data.record.mode !== run.mode ||
    data.record.artifact_manifest_sha256 !== run.artifact_manifest_sha256 ||
    data.record.artifact_content_sha256 !== run.artifact_content_sha256 || data.record.created_us !== run.created_us ||
    data.record.parent_id !== run.parent_id || data.outcome_count !== detail.outcome_count) fail();
  const {trials_in_snapshot: family, trial_rank: rank, trials_on_revision: revision} = data;
  if (run.mode === 'synthetic' && (family !== null || rank !== null || revision !== null)) fail();
  if (run.mode === 'native' && (family === null || rank === null || revision === null || rank > family || family > revision)) fail();

  const summaries = new Map(detail.summaries.map(s => [s.cohort + s.horizon_us, s]));
  const evidence = new Map<string, boolean>();
  for (const cell of data.cells) {
    const key = cell.cohort + cell.horizon_us;
    const summary = summaries.get(key);
    if (!summary || evidence.has(key) || cell.mean_return !== summary.mean_return ||
      (['anchors', 'eligible', 'censored', 'excluded', 'overlap_rejected'] as const).some(k => String(cell[k]) !== summary[k])) fail();
    evidence.set(key, cell.insufficient_evidence);
    const signs = [cell.positive, cell.negative, cell.zero];
    const distribution = [cell.minimum_return, cell.p25_return, cell.median_return, cell.p75_return, cell.maximum_return];
    const empty = cell.eligible === 0;
    const clusters = cell.independent_clusters;
    if ((clusters === 0) !== empty || clusters > cell.eligible ||
      cell.insufficient_evidence !== (clusters < 30 || cell.eligible < 30) ||
      !validInterval(cell.mean_ci_low, cell.mean_ci_high, clusters < 2)) fail();
    if (signs.reduce((sum, sign) => sum + sign.count, 0) !== cell.eligible ||
      signs.some(sign => (sign.share === null) !== empty) ||
      [cell.mean_return, ...distribution].some(ratio => (ratio === null) !== empty)) fail();
  }
  if (evidence.size !== summaries.size) fail();

  const compared = new Set<string>();
  for (const comparison of data.comparisons) {
    const {horizon_us: h, event_eligible: events} = comparison;
    const baseline = 'comparison_cohort' in comparison;
    const key = (baseline ? 'baseline' : 'control') + h;
    const referenceCount = baseline ? comparison.baseline_eligible : comparison.control_eligible;
    if (!events || !referenceCount || compared.has(key) || summaries.get('event' + h)?.eligible !== String(events) ||
      summaries.get(key)?.eligible !== String(referenceCount)) fail();
    if (comparison.insufficient_evidence !== (evidence.get('event' + h) || evidence.get(key)) ||
      !validInterval(comparison.difference_ci_low, comparison.difference_ci_high, comparison.difference_ci_reason !== null)) fail();
    compared.add(key);
  }
  for (const summary of detail.summaries) {
    if (summary.cohort === 'event') continue;
    const h = summary.horizon_us;
    const bothEligible = Number(summaries.get('event' + h)?.eligible) > 0 && Number(summary.eligible) > 0;
    if (compared.has(summary.cohort + h) !== bothEligible) fail();
  }
  return data;
}
export type StreamedStatistics = ReturnType<typeof parseStreamedStatistics>;

function cursorOffset(cursor: string, artifact: string) {
  const [id, offset] = pattern(/^streamed-study-artifact-v1_[0-9a-f]{64}:(0|[1-9][0-9]{0,3})$/)(cursor).split(':');
  if (id !== artifact || Number(offset) > MAX_OUTCOMES) fail();
  return Number(offset);
}
// Mirrors backend study_artifact._refs for every rule's declared window.
function checkEvent(row: ReturnType<typeof parseStudyOutcome>, spec: StreamedSpec, lag: string, rangeStart: string) {
  const [left, right] = specRule(spec).window(spec);
  const step = BigInt(spec.timeframe_s) * 1_000_000n;
  const marker = BigInt(row.event_time_us);
  const available = BigInt(row.available_at_us);
  const lagUs = BigInt(lag);
  const first = marker - BigInt(left) * step;
  if (row.input_refs.length !== left + right + 1 || first < BigInt(rangeStart) || first % step !== 0n ||
    available !== marker + BigInt(right + 1) * step + lagUs ||
    (row.start && BigInt(row.start.available_at_us) < available)) fail();
  for (const [index, ref] of row.input_refs.entries()) {
    const start = first + BigInt(index) * step;
    const end = start + step;
    if (ref.coverage !== 'complete' || BigInt(ref.start_us) !== start || BigInt(ref.end_us) !== end ||
      BigInt(ref.available_at_us) !== end + lagUs) fail();
  }
}

function checkFxEvent(row: ReturnType<typeof parseStudyOutcome>, spec: StreamedSpec, edges: bigint[], releases: bigint[]) {
  const [left, right] = specRule(spec).window(spec);
  const first = edges.indexOf(BigInt(row.event_time_us)) - left;
  const confirmed = releases[first + left + right];
  if (first < 0 || confirmed === undefined || row.input_refs.length !== left + right + 1 ||
    BigInt(row.available_at_us) !== confirmed ||
    (row.start && BigInt(row.start.available_at_us) < BigInt(row.available_at_us))) fail();
  for (const [index, ref] of row.input_refs.entries()) {
    if (ref.coverage !== 'complete' || BigInt(ref.start_us) !== edges[first + index] ||
      BigInt(ref.end_us) !== edges[first + index + 1] ||
      BigInt(ref.available_at_us) !== releases[first + index]) fail();
  }
}

/** The latest close of the first release at or after the target, -1 when there is none. */
function scheduledFxBar(releases: bigint[], target: bigint): number {
  const release = releases.find(at => at >= target);
  return release === undefined ? -1 : releases.lastIndexOf(release);
}

function checkFxEndpoints(row: ReturnType<typeof parseStudyOutcome>, edges: bigint[], releases: bigint[], maxDelay: string) {
  const anchor = BigInt(row.available_at_us);
  const start = scheduledFxBar(releases, anchor);
  const limit = edges.at(-1)!;
  const delay = BigInt(maxDelay);
  const check = (point: NonNullable<typeof row.start>, index: number, target: bigint) => {
    const release = releases[index];
    if (release === undefined || release >= limit || release - target > delay ||
      BigInt(point.bar_start_us) !== edges[index] || BigInt(point.bar_end_us) !== edges[index + 1] ||
      BigInt(point.available_at_us) !== release) fail();
  };
  if (row.start) check(row.start, start, anchor);
  if (row.start && row.end) {
    const target = releases[start] + BigInt(row.horizon_us);
    const end = scheduledFxBar(releases, target);
    check(row.end, end, target);
    const touch = row.path?.touch_available_at_us;
    // The entry closes its release group, so every path bar is released after the entry.
    if (touch != null && !releases.slice(start + 1, end + 1).includes(BigInt(touch))) fail();
  }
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
  const {range, horizons_us, controls_us, series: {bars, spec}} = detail.protocol;
  const fx = detail.quality_scope === FX_SCOPE ? detail.protocol : null;
  const edges = fx ? fxProtocolEdges(fx) : [];
  const releases = fx ? fxReleaseTimes(edges, bars.lag_us, fx.fx_release_delays) : [];
  const baseline = new Set(detail.quality_scope === FX_SCOPE
    ? fxBaselineTimes(detail.protocol, edges, releases) : baselineTimes(detail.protocol));
  let bytes = 0;
  const keys = new Set<string>();
  for (const row of page.rows) {
    const key = [row.cohort, row.event_time_us, row.horizon_us].join(':');
    if (keys.has(key) || !horizons_us.includes(row.horizon_us) || BigInt(row.available_at_us) < BigInt(range.start_us) ||
      BigInt(row.available_at_us) >= BigInt(range.end_us)) fail();
    if (row.cohort === 'event' && fx) checkFxEvent(row, spec, edges, releases);
    else if (row.cohort === 'event') checkEvent(row, spec, bars.lag_us, range.start_us);
    else {
      const validSlot = row.cohort === 'baseline' ? baseline.has(row.event_time_us) : controls_us.includes(row.event_time_us);
      if (!validSlot || row.event_time_us !== row.available_at_us || row.input_refs.length !== 0) fail();
    }
    if (fx?.fx_release_delays !== undefined) checkFxEndpoints(row, edges, releases, fx.max_delay_us);
    // A path is on every row of a run that asked for path outcomes, and on no other row.
    if ((row.path !== undefined) !== (detail.protocol.path_barriers !== undefined)) fail();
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
export async function streamedPreflight(body: StreamedBody, signal: AbortSignal) {
  const parsed = streamedBody(body);
  const fx = 'series_family' in parsed;
  const value = parseStreamedPreflight(await send('/preflight', signal, parsed), fx);
  if (value.available && (fx !== (value.fx_evidence !== null) ||
    (value.fx_evidence && !fxEvidenceMatches(value.fx_evidence, parsed)))) fail();
  if (!fx && value.message !== null) fail();
  if (value.available && parsed.quality_sha256 !== undefined && value.quality_sha256 !== parsed.quality_sha256) fail();
  return value;
}
export async function streamedStart(body: StreamedBody, key: string, signal: AbortSignal) {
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
export const parseStudyCapacity = (v: unknown) => {
  const c = shape({jobs: shape({used: integer, limit: integer, prunable: integer}),
    runs: shape({used: integer, limit: integer}), retention_days: integer})(unwrapStudy(v));
  if (BigInt(c.jobs.prunable) > BigInt(c.jobs.used) || c.jobs.limit === '0' || c.runs.limit === '0') fail();
  return c;
};
export type StudyCapacity = ReturnType<typeof parseStudyCapacity>;
/** LQA-03: ledger usage for the form; read-only. */
export async function streamedCapacity(signal: AbortSignal) {
  return parseStudyCapacity(await send('/capacity', signal));
}
export async function streamedHistory(after: string | null, signal: AbortSignal) {
  const params = new URLSearchParams({limit: '25', ...(after === null ? {} : {after: uuid(after)})});
  return parseStreamedHistory(await send('/history?' + params, signal), after, 25);
}
export async function streamedDetail(id: string, signal: AbortSignal) {
  return parseStreamedDetail(await send('/history/' + uuid(id), signal), id);
}
export async function streamedStatistics(detail: StreamedDetail, signal: AbortSignal) {
  return parseStreamedStatistics(await send('/history/' + detail.record.id + '/statistics', signal), detail);
}
export async function streamedOutcomes(detail: StreamedDetail, cursor: string | null, limit: number, signal: AbortSignal) {
  if (cursor !== null) cursorOffset(cursor, detail.record.artifact_id);
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) fail();
  const params = new URLSearchParams({limit: String(limit), ...(cursor === null ? {} : {cursor})});
  return parseOutcomePage(await send('/history/' + detail.record.id + '/outcomes?' + params, signal), detail, cursor, limit);
}
