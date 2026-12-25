export type Market = 'spot' | 'usd_m_perpetual';
export type TF = '1m' | '5m' | '15m';
export type Coverage = 'complete' | 'recovered' | 'unknown' | 'excluded';
export interface Source {
  file_id: string; name: string; size: string; sha256: string; schema_id: string;
  market: Market; feed: 'raw' | 'agg'; source_profile: string; date: string; validation_method: string;
}
export interface Series {
  series_id: string; revision_id: string; market: Market; feed: 'raw' | 'agg'; source_profile: string;
  metadata_version: string; normalizer_version: string; from_us: string; to_us: string; available: boolean;
  validation_methods: string[]; observed_at_us: string;
}
export const metrics = ['open', 'high', 'low', 'close', 'buy_base', 'sell_base', 'volume_base',
  'delta_base', 'quote_volume', 'delta_percent', 'cvd_base'] as const;
export type Metric = typeof metrics[number];
export type Bar = Record<Metric, string | null> & {
  start_us: string; end_us: string; execution_count: string | null; aggregate_event_count: string | null;
  segment_id: string | null; anchor_us: string; partial_start: boolean; unavailable_reason: string | null;
  quality_reasons: string[]; quality: { coverage: Coverage; lifecycle: 'final'; integrity: 'ok'; baseline: 'not_enabled' };
  e1: { value: null; reason: 'not_enabled' };
};
export interface Job {
  job_id: string; state: string; phase: string; progress_rows: string; error_code: string | null;
  revision_id: string | null; cancellation_requested: boolean;
}
export interface Meta {
  request_id: string; revision_id: string | null; series_id: string | null; config_hash: string | null;
  next_cursor: string | null; truncated: false;
}
export interface Pair {
  start_us: string; end_us: string; spot: Bar; perp: Bar; shared_coverage: Coverage; opposite_delta: boolean | null;
}
export interface PairMeta extends Meta {
  spot_series_id: string; perp_series_id: string; spot_revision_id: string; perp_revision_id: string;
  spot_config_hash: string; perp_config_hash: string; mask_version: string;
}
const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const hashPattern = /^[0-9a-f]{64}$/;
export function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw Error('invalid_response');
  return value as Record<string, unknown>;
}
export function text(value: unknown): string {
  if (typeof value !== 'string' || value.length > 4096) throw Error('invalid_response');
  return value;
}
function bool(value: unknown): boolean {
  if (typeof value !== 'boolean') throw Error('invalid_response');
  return value;
}
export function integer(value: unknown): string {
  const result = text(value);
  if (!/^(0|[1-9][0-9]*)$/.test(result) || result.length > 38) throw Error('invalid_response');
  return result;
}
function time(value: unknown): string {
  const result = integer(value);
  if (BigInt(result) < 1735689600000000n || BigInt(result) > 4102444800000000n) throw Error('invalid_response');
  return result;
}
function id(value: unknown): string {
  const result = text(value); if (!uuidPattern.test(result)) throw Error('invalid_response'); return result;
}
function hash(value: unknown): string {
  const result = text(value); if (!hashPattern.test(result)) throw Error('invalid_response'); return result;
}
function oneOf<T extends string>(value: unknown, options: readonly T[]): T {
  if (typeof value !== 'string' || !options.includes(value as T)) throw Error('invalid_response');
  return value as T;
}
function nullable<T>(value: unknown, parse: (v: unknown) => T): T | null { return value === null ? null : parse(value); }
function list<T>(value: unknown, parse: (v: unknown) => T, max = 5000): T[] {
  if (!Array.isArray(value) || value.length > max) throw Error('invalid_response'); return value.map(parse);
}
export function parseMetric(key: Metric, value: unknown): string | null {
  return nullable(value, raw => {
    const s = text(raw); const scale = key === 'quote_volume' ? 16 : key === 'delta_percent' ? 12 : 8;
    if (!new RegExp(`^-?[0-9]+\\.[0-9]{${scale}}$`).test(s) || s.replace(/[-.]/g, '').length > 38) throw Error('invalid_response');
    return s;
  });
}
export function parseBar(value: unknown): Bar {
  const v = object(value), q = object(v.quality), e1 = object(v.e1);
  const result = {
    start_us: time(v.start_us), end_us: time(v.end_us), anchor_us: time(v.anchor_us),
    segment_id: nullable(v.segment_id, id), partial_start: bool(v.partial_start),
    execution_count: nullable(v.execution_count, integer), aggregate_event_count: nullable(v.aggregate_event_count, integer),
    unavailable_reason: nullable(v.unavailable_reason, text), quality_reasons: list(v.quality_reasons, text, 10),
    quality: { coverage: oneOf(q.coverage, ['complete', 'recovered', 'unknown', 'excluded'] as const),
      lifecycle: oneOf(q.lifecycle, ['final'] as const), integrity: oneOf(q.integrity, ['ok'] as const),
      baseline: oneOf(q.baseline, ['not_enabled'] as const) },
    e1: { value: null, reason: oneOf(e1.reason, ['not_enabled'] as const) },
  } as Bar;
  if (e1.value !== null || BigInt(result.start_us) >= BigInt(result.end_us)) throw Error('invalid_response');
  for (const key of metrics) result[key] = parseMetric(key, v[key]);
  if (result.quality.coverage === 'unknown' || result.quality.coverage === 'excluded') {
    if (metrics.some(key => result[key] !== null) || result.execution_count !== null || result.aggregate_event_count !== null || result.segment_id !== null) throw Error('invalid_response');
  } else if (['buy_base', 'sell_base', 'volume_base', 'delta_base', 'quote_volume', 'cvd_base'].some(k => result[k as Metric] === null) || result.segment_id === null) throw Error('invalid_response');
  return result;
}
function parseMeta(value: unknown): Meta {
  const v = object(value);
  if (v.truncated !== false) throw Error('invalid_response');
  return { request_id: id(v.request_id), series_id: nullable(v.series_id, id), revision_id: nullable(v.revision_id, id),
    config_hash: nullable(v.config_hash, hash), next_cursor: nullable(v.next_cursor, text), truncated: false };
}
export function parseBars(value: unknown, series: Series, start: string, end: string, tf: TF): { data: Bar[]; meta: Meta } {
  const v = object(value), meta = parseMeta(v.meta), data = list(v.data, parseBar);
  if (meta.series_id !== series.series_id || meta.revision_id !== series.revision_id || meta.config_hash === null) throw Error('response_identity_mismatch');
  const step = { '1m': 60n, '5m': 300n, '15m': 900n }[tf] * 1000000n;
  for (let i = 0; i < data.length; i++) {
    const t = BigInt(data[i].start_us);
    if (t < BigInt(start) || BigInt(data[i].end_us) > BigInt(end) || t % step || BigInt(data[i].end_us) - t !== step || (i > 0 && t !== BigInt(data[i - 1].end_us))) throw Error('invalid_response');
  }
  return { data, meta };
}
function parseSource(value: unknown): Source {
  const v = object(value);
  return { file_id: id(v.file_id), name: text(v.name), size: integer(v.size), sha256: hash(v.sha256), schema_id: text(v.schema_id),
    market: oneOf(v.market, ['spot', 'usd_m_perpetual'] as const), feed: oneOf(v.feed, ['raw', 'agg'] as const),
    source_profile: oneOf(v.source_profile, ['vision_archive', 'synthetic_fixture'] as const), date: text(v.date), validation_method: text(v.validation_method) };
}
function parseSeries(value: unknown): Series {
  const v = object(value);
  if (v.symbol !== 'BTCUSDT' || v.base !== 'BTC' || v.quote !== 'USDT' || v.rights_policy !== 'research_only') throw Error('invalid_response');
  return { series_id: id(v.series_id), revision_id: id(v.revision_id), market: oneOf(v.market, ['spot', 'usd_m_perpetual'] as const),
    feed: oneOf(v.feed, ['raw', 'agg'] as const), source_profile: oneOf(v.source_profile, ['vision_archive', 'synthetic_fixture'] as const),
    metadata_version: text(v.metadata_version), normalizer_version: text(v.normalizer_version),
    from_us: time(v.from_us), to_us: time(v.to_us), available: bool(v.available),
    validation_methods: list(v.validation_methods, text, 100), observed_at_us: time(v.observed_at_us) };
}
function parseJob(value: unknown): Job {
  const v = object(value);
  return { job_id: id(v.job_id), state: oneOf(v.state, ['queued', 'running', 'validating', 'committing', 'succeeded', 'failed', 'cancelled', 'interrupted']),
    phase: text(v.phase), progress_rows: integer(v.progress_rows), error_code: nullable(v.error_code, text),
    revision_id: nullable(v.revision_id, id), cancellation_requested: bool(v.cancellation_requested) };
}
export class ApiError extends Error {
  /** `note`: the server's own sentence or the years it names, kept only where the interface shows them. */
  constructor(public code: string, public status: number, public retryAfter = 0, public note: string | null = null,
    /** The saved run a refusal points to. */ public runId: string | null = null) { super(code); }
}
let csrf = '';
export async function request(path: string, signal?: AbortSignal, body?: object, key?: string, version: 'v1' | 'v2' = 'v1', timeout = 35000): Promise<unknown> {
  const response = await fetch('/api/' + version + path, { method: body === undefined ? 'GET' : 'POST', credentials: 'same-origin',
    signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(timeout)]) : AbortSignal.timeout(timeout),
    headers: body === undefined ? {} : { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf, ...(key ? { 'Idempotency-Key': key } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body) });
  const value: unknown = await response.json();
  if (!response.ok) {
    const e = object(object(value).error);
    const retry = response.headers.get('Retry-After');
    const missing = e.code === 'years_not_loaded' && Array.isArray(e.details) ? e.details.slice(0, 30).map((d: unknown) => object(d).year) : [];
    const years = missing.length > 0 && missing.every(year => typeof year === 'string' && /^[0-9]{4}$/.test(year)) ? missing.join(', ') : null;
    const note = e.code === 'fx_study_insufficient_coverage' && typeof e.message === 'string' && e.message.length <= 512 ? e.message : years;
    const detail: unknown = e.code === 'final_exists' && Array.isArray(e.details) ? e.details[0]?.run_id : null;
    const run = typeof detail === 'string' && /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(detail) ? detail : null;
    throw new ApiError(text(e.code), response.status, retry && /^[0-9]{1,4}$/.test(retry) ? Math.min(Number(retry), 3600) : 0, note, run);
  }
  return value;
}
export async function authorize(token: string | null, signal: AbortSignal): Promise<void> {
  if (token) await request('/session/bootstrap', signal, { startup_token: token });
  const session = object(object(await request('/session', signal)).data);
  csrf = text(session.csrf_token);
  if (csrf.length < 32 || session.mode !== 'historical_research') throw Error('invalid_response');
}
export async function sources(signal?: AbortSignal): Promise<Source[]> { return list(object(await request('/source-files', signal)).data, parseSource, 100); }
export async function series(signal?: AbortSignal): Promise<Series[]> { return list(object(await request('/series', signal)).data, parseSeries, 100); }
export async function importSource(source: Source, key: string, signal?: AbortSignal): Promise<Job> {
  return parseJob(object(await request('/imports', signal, { source_file_ids: [source.file_id], market: source.market,
    feed: source.feed, normalizer_version: 'v1' }, key)).data);
}
export async function job(id: string, signal: AbortSignal): Promise<Job> { return parseJob(object(await request(`/jobs/${id}`, signal)).data); }
export async function cancel(id: string): Promise<Job> { return parseJob(object(await request(`/jobs/${id}/cancel`, undefined, {})).data); }
export async function bars(s: Series, start: string, end: string, tf: TF, signal: AbortSignal): Promise<{ data: Bar[]; meta: Meta }> {
  const params = new URLSearchParams({ from_us: start, to_us: end, tf, revision_id: s.revision_id, limit: '2000' });
  const result = parseBars(await request(`/series/${s.series_id}/bars?${params}`, signal), s, start, end, tf);
  if (result.meta.next_cursor !== null || result.data[0]?.start_us !== start || result.data.at(-1)?.end_us !== end) throw Error('range_incomplete');
  return result;
}
export async function pairs(spot: Series, perp: Series, start: string, end: string, tf: TF, signal: AbortSignal): Promise<{ data: Pair[]; meta: PairMeta }> {
  const params = new URLSearchParams({ spot_series_id: spot.series_id, perp_series_id: perp.series_id,
    spot_revision_id: spot.revision_id, perp_revision_id: perp.revision_id, from_us: start, to_us: end, tf });
  const v = object(await request('/pairs?' + params, signal)), rawMeta = object(v.meta);
  const meta: PairMeta = { ...parseMeta(rawMeta), spot_series_id: id(rawMeta.spot_series_id), perp_series_id: id(rawMeta.perp_series_id),
    spot_revision_id: id(rawMeta.spot_revision_id), perp_revision_id: id(rawMeta.perp_revision_id),
    spot_config_hash: hash(rawMeta.spot_config_hash), perp_config_hash: hash(rawMeta.perp_config_hash), mask_version: text(rawMeta.mask_version) };
  if (meta.spot_series_id !== spot.series_id || meta.perp_series_id !== perp.series_id || meta.spot_revision_id !== spot.revision_id || meta.perp_revision_id !== perp.revision_id || meta.mask_version !== 'paired-union-v1') throw Error('response_identity_mismatch');
  const data = list(v.data, raw => {
    const row = object(raw), a = parseBar(row.spot), b = parseBar(row.perp);
    const result: Pair = { start_us: time(row.start_us), end_us: time(row.end_us), spot: a, perp: b,
      shared_coverage: oneOf(row.shared_coverage, ['complete', 'recovered', 'unknown', 'excluded'] as const), opposite_delta: nullable(row.opposite_delta, bool) };
    if (a.start_us !== b.start_us || a.start_us !== result.start_us || a.end_us !== b.end_us || a.end_us !== result.end_us || a.quality.coverage !== result.shared_coverage || b.quality.coverage !== result.shared_coverage) throw Error('invalid_response');
    return result;
  }, 2000);
  if (data[0]?.start_us !== start || data.at(-1)?.end_us !== end) throw Error('range_incomplete');
  for (let i = 1; i < data.length; i++) if (data[i].start_us !== data[i - 1].end_us) throw Error('range_incomplete');
  return { data, meta };
}
export const revisionRecovery = 'Revision недоступна. Повторний імпорт у цей store не відновлює її. Зупиніть launcher, збережіть старий store без змін і запустіть окремий новий LIQVA_DATA_ROOT; імпортуйте перевірене справне джерело. Старі revision IDs та історія не переносяться. Див. README: «Недоступна revision». Повний restore — DEV-13.';
export function errorLabel(error: unknown, includeCode = true): string {
  if (error instanceof ApiError) {
    if (error.status === 429) return error.retryAfter > 0
      ? `Сервер зайнятий, повторіть через ${error.retryAfter} с.`
      : 'Сервер зайнятий. Повторіть запит пізніше.';
    const labels: Record<string, string> = { session_required: 'Сесію втрачено. Перезапустіть локальний launcher і відкрийте нове bootstrap-посилання.',
      capacity_busy: 'Сервер зайнятий. Повторіть запит пізніше.', revision_unavailable: revisionRecovery,
      numeric_out_of_domain: 'Точний CVD перевищує підтримуваний числовий діапазон. Це числова помилка, а не відсутність ринкових даних.',
      invalid_parameters: 'Перевірте межі UTC, TF та вибрані джерела.', csrf_forbidden: 'Сесію змінено. Оновіть сторінку.',
      job_busy: 'Черга імпорту заповнена.', query_cancelled: 'Запит скасовано або перевищено час очікування.' };
    return labels[error.code] ?? (includeCode ? `Операція не виконана (${error.code}).` : 'Операція не виконана.');
  }
  return error instanceof Error && error.name === 'TimeoutError' ? 'Сервер не відповів вчасно. Повторіть запит.' : 'Помилка з’єднання або некоректна відповідь сервера.';
}
