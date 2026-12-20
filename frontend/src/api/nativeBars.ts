import { integer, metrics, parseMetric, text, type Metric, type TF } from './client';
import {
  array, hash, nativeGet, nativeIdentity, nativeInstrumentId, nativeRevisionPath, nativeSeriesId,
  one, pattern, shape, uuid, validateNativeIdentity, type NativeDataset, type NativeReference,
} from './native';

const END_US = 4102444800000000n;
const MAX_SLOTS = 2000;
// Native crypto bars only; legacy Lab charts keep the base `TF`.
const steps = { '1m': 60000000n, '5m': 300000000n, '15m': 900000000n, '1h': 3600000000n, '4h': 14400000000n, '1d': 86400000000n };
export type NativeTF = TF | '1h' | '4h' | '1d';
export const nativeTimeframes = Object.keys(steps) as NativeTF[];
const fail = (): never => { throw Error('invalid_response'); };
const mismatch = (): never => { throw Error('response_identity_mismatch'); };
const nullable = <T>(parse: (v: unknown) => T) => (v: unknown) => v === null ? null : parse(v);
const time = (v: unknown): string => {
  const s = integer(v);
  return BigInt(s) <= END_US ? s : fail();
};

export type NativeRange = { start: string; end: string; tf: NativeTF };
export type NativeBarQuery = NativeRange & { asOf: string };

export function nativeRange(start: string, end: string, tf: string): NativeRange | null {
  if (!Object.hasOwn(steps, tf)) return null;
  try {
    const width = BigInt(time(end)) - BigInt(time(start));
    const native = tf as NativeTF;
    return width > 0n && width <= steps[native] * BigInt(MAX_SLOTS) ? { start, end, tf: native } : null;
  } catch { return null; }
}

function window(query: NativeBarQuery) {
  if (!nativeRange(query.start, query.end, query.tf)) fail();
  const step = steps[query.tf], start = BigInt(query.start), end = BigInt(query.end), cutoff = BigInt(time(query.asOf));
  const floor = start / step * step, first = (start + step - 1n) / step * step;
  const last = (end < cutoff ? end : cutoff) / step * step;
  const nonempty = last > first;
  return { first, last, step, slots: nonempty ? (last - first) / step : 0n,
    anchor: (nonempty ? first : floor).toString(), admissionFrom: nonempty ? first.toString() : query.start,
    admissionTo: nonempty ? last.toString() : query.end };
}

const metricFields = Object.fromEntries(
  metrics.map(key => [key, (value: unknown) => parseMetric(key, value)]),
) as Record<Metric, (value: unknown) => string | null>;
const segment = pattern(/^segment2_[0-9a-f]{64}$/);
const nativeBar = shape({
  ...metricFields, start_us: time, end_us: time, execution_count: one(null), aggregate_event_count: nullable(integer),
  coverage: one('complete', 'unknown', 'excluded'), reasons: text, unavailable_reason: nullable(text),
  cvd_unavailable_reason: nullable(text), segment_id: nullable(segment), segment_start_us: nullable(time),
  anchor_us: time, partial_start: one(true, false), algorithm_available_at_us: time,
});
const admission = shape({ record_sha256: hash, quality_sha256: hash, range: shape({ start_us: time, end_us: time }) });
const chart = shape({
  dataset: shape({ instrument_id: nativeInstrumentId, series_id: nativeSeriesId, revision_id: uuid,
    manifest_sha256: hash, identity: nativeIdentity, observed_at_us: integer }),
  request: shape({ range_start_us: time, range_end_us: time, as_of_us: time, timeframe_s: one('60', '300', '900', '3600', '14400', '86400'),
    anchor_us: time, warmup: one('none'), lag_us: one('0'), resets_us: array(time, 0),
    boundary_policy: one('whole-contained-epoch-aligned-bars-only') }),
  algorithm: one('completed-agg-bars-v1'), availability: one('latest-final-not-point-in-time'),
  availability_semantics: one('algorithm-close-plus-lag-only'), delta_percent_profile: one('decimal100-half-even-scale12-v1'),
  quality: shape({ policy: one('native-manifest-unknown-v1', 'published-source-complete-v1'), source_admission: nullable(admission) }),
  bars: array(nativeBar, MAX_SLOTS),
});
const envelope = shape({ data: chart,
  meta: shape({ request_id: uuid, truncated: one(false), contract_version: one('native-bars-v1') }) });
export type NativeBar = ReturnType<typeof nativeBar>;
export type NativeBars = ReturnType<typeof envelope>;

const prices = ['open', 'high', 'low', 'close'] as const;
const totals = ['buy_base', 'sell_base', 'volume_base', 'delta_base', 'quote_volume'] as const;
const zero = (value: string | null) => value !== null && /^-?0+\.0+$/.test(value);

export async function parseNativeBars(
  value: unknown, ref: NativeReference, query: NativeBarQuery, expected?: NativeDataset,
): Promise<NativeBars> {
  const response = envelope(value), { dataset, request, quality, bars } = response.data;
  if (ref.series_id !== dataset.series_id || ref.revision_id !== dataset.revision_id) mismatch();
  if (expected && (expected.manifest.series_id !== dataset.series_id || expected.manifest.revision_id !== dataset.revision_id ||
    expected.instrument_id !== dataset.instrument_id || expected.manifest_sha256 !== dataset.manifest_sha256 ||
    expected.manifest.observed_at_us !== dataset.observed_at_us)) mismatch();
  await validateNativeIdentity(dataset.identity, dataset.instrument_id, dataset.series_id);
  const w = window(query);
  if (request.range_start_us !== query.start || request.range_end_us !== query.end || request.as_of_us !== query.asOf ||
      request.timeframe_s !== (w.step / 1000000n).toString() || request.anchor_us !== w.anchor || BigInt(bars.length) !== w.slots) fail();
  const proof = quality.source_admission;
  if ((quality.policy === 'published-source-complete-v1') !== (proof !== null)) fail();
  if (proof && (proof.range.start_us !== w.admissionFrom || proof.range.end_us !== w.admissionTo)) fail();

  let active: NativeBar | null = null;
  const segments = new Set<string>();
  let start = w.first;
  for (const bar of bars) {
    const end = start + w.step;
    if (bar.start_us !== start.toString() || bar.end_us !== end.toString() ||
      bar.algorithm_available_at_us !== bar.end_us || bar.anchor_us !== w.anchor) fail();
    start = end;
    if (bar.coverage !== 'complete') {
      if (metrics.some(key => bar[key] !== null) || bar.aggregate_event_count !== null ||
        bar.segment_id !== null || bar.segment_start_us !== null || !bar.partial_start ||
        !bar.reasons || bar.reasons !== bar.unavailable_reason || bar.reasons !== bar.cvd_unavailable_reason ||
        (!proof && bar.coverage !== 'unknown')) fail();
      active = null;
      continue;
    }
    if (!proof || bar.aggregate_event_count === null || bar.cvd_base === null || !bar.segment_id ||
      bar.reasons !== '' || bar.cvd_unavailable_reason !== null || totals.some(key => bar[key] === null)) fail();
    if (bar.aggregate_event_count === '0') {
      if (prices.some(key => bar[key] !== null) || !totals.every(key => zero(bar[key])) ||
          bar.delta_percent !== null || bar.unavailable_reason !== 'zero_volume') fail();
    } else if (prices.some(key => bar[key] === null) || bar.delta_percent === null ||
        zero(bar.volume_base) || bar.unavailable_reason !== null) fail();
    if (active) {
      if (bar.segment_id !== active.segment_id || bar.segment_start_us !== active.segment_start_us) fail();
    } else {
      if (bar.segment_start_us !== bar.start_us || segments.has(bar.segment_id!)) fail();
      segments.add(bar.segment_id!);
      active = bar;
    }
    if (bar.partial_start !== (bar.segment_start_us !== w.anchor)) fail();
  }
  return response;
}

export async function nativeBars(ref: NativeReference, query: NativeBarQuery, signal: AbortSignal, expected?: NativeDataset): Promise<NativeBars> {
  signal.throwIfAborted();
  window(query);
  const params = new URLSearchParams({ from_us: query.start, to_us: query.end, as_of_us: query.asOf, tf: query.tf });
  const result = await parseNativeBars(await nativeGet(nativeRevisionPath(ref.series_id, ref.revision_id) + '/bars?' + params, signal), ref, query, expected);
  signal.throwIfAborted();
  return result;
}
