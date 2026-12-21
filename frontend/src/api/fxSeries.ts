import { integer, request, text } from './client';
import { array, hash, nativeSeriesId, one, pattern, shape, uuid } from './native';
import { unwrapStudy } from './studyJobs';

export const TICKS = 'fx-ticks-bid-v1';
export const M1 = 'fx-m1-bid-v1';
export const fxFamily = one(TICKS, M1);
export const fxSymbol = pattern(/^[A-Z]{6}$/);
export const fxInstrument = shape({symbol: fxSymbol, venue: one('otc'), market: one('forex')});
export const fxSeriesRef = {series_id: nativeSeriesId, revision_id: uuid, manifest_sha256: hash};
const fail = (): never => { throw Error('invalid_response'); };
const nonempty = (v: unknown) => text(v).trim() ? text(v) : fail();
const bool = one(true, false);
const sourceInstrument = shape({
  ...{symbol: fxSymbol, venue: one('otc'), market: one('forex')},
  identity_version: one('instrument-v2'), provider: one('mt5'), asset_class: one('forex'),
  base_currency: pattern(/^[A-Z]{3}$/), quote_currency: pattern(/^[A-Z]{3}$/), settlement_currency: one(null),
});
const profileFields = {
  instrument: sourceInstrument, symbol: fxSymbol, server: nonempty, basis: one('bid'),
  digits: (v: unknown) => v === 3 || v === 5 ? v : fail(),
  server_profile: shape({
    zone: nonempty, week_open: one('market', 'server_midnight'), tick_counts: bool, verified: nonempty,
  }),
};
const m1Profile = shape({...profileFields, family: one(M1), version: one('mt5-m1-bars-csv-v1')});
const ticksProfile = shape({...profileFields, family: one(TICKS), event_kind: one('quote'),
  format: one('mt5-ticks-csv-v1'), timebase: nonempty, precision: one('ms'),
  spread_policy: one('retain_mark_nonpositive'),
});
export function parseFxProfile(value: unknown, family: ReturnType<typeof fxFamily>) {
  const profile = (family === TICKS ? ticksProfile : m1Profile)(value);
  const {symbol, instrument} = profile;
  if (instrument.symbol !== symbol || instrument.base_currency !== symbol.slice(0, 3) ||
    instrument.quote_currency !== symbol.slice(3) || profile.digits !== (symbol.endsWith('JPY') ? 3 : 5)) fail();
  return profile;
}

const coverage = shape({start_us: integer, end_us: integer, loaded_minutes: integer, observed_minutes: integer});
export const MINUTE_US = 60_000_000n;
export function parseFxSeries(value: unknown) {
  const series = shape({series_family: fxFamily, ...fxSeriesRef, profile: (v: unknown) => v, coverage,
    volume_unavailable_reason: one('fx_quote_bars_no_executed_volume'),
  })(value);
  const {start_us, end_us, loaded_minutes, observed_minutes} = series.coverage;
  if (BigInt(start_us) >= BigInt(end_us) || BigInt(end_us) > 4102444800000000n ||
    BigInt(loaded_minutes) * MINUTE_US > BigInt(end_us) - BigInt(start_us) ||
    BigInt(observed_minutes) > BigInt(loaded_minutes)) fail();
  return {...series, profile: parseFxProfile(series.profile, series.series_family)};
}
export type FxSeries = ReturnType<typeof parseFxSeries>;
export type FxPeriod = {start: bigint; end: bigint};

export async function streamedFxSeries(signal: AbortSignal) {
  const {series} = shape({series: array(parseFxSeries, 64)})(
    unwrapStudy(await request('/research/streamed/fx-series', signal, undefined, undefined, 'v2')));
  if (new Set(series.map(s => s.series_id)).size !== series.length) fail();
  return series;
}

export function seriesBounds(s: FxSeries): FxPeriod {
  return {start: BigInt(s.coverage.start_us), end: BigInt(s.coverage.end_us)};
}
export function covers(s: FxSeries, {start, end}: FxPeriod): boolean {
  const bounds = seriesBounds(s);
  return start < end && bounds.start <= start && end <= bounds.end;
}
export function contiguous(s: FxSeries): boolean {
  const {start, end} = seriesBounds(s);
  return BigInt(s.coverage.loaded_minutes) * MINUTE_US === end - start;
}
export function candidates(series: FxSeries[], symbol: string) {
  return series.filter(s => s.profile.symbol === symbol).sort((a, b) =>
    a.series_family !== b.series_family ? a.series_family === TICKS ? -1 : 1 :
      a.series_id < b.series_id ? -1 : a.series_id > b.series_id ? 1 : 0);
}
export function intersection(a: FxPeriod, b: FxPeriod): FxPeriod {
  return {start: a.start > b.start ? a.start : b.start, end: a.end < b.end ? a.end : b.end};
}
export function autoSource(series: FxSeries[], symbol: string, period: FxPeriod) {
  const options = candidates(series, symbol);
  const eligible = (s: FxSeries) => covers(s, period) && contiguous(s);
  const ticks = options.filter(s => s.series_family === TICKS);
  const m1 = options.find(s => s.series_family === M1 && covers(s, period)) ?? null;
  const partial = ticks.find(s => {
    const overlap = intersection(seriesBounds(s), period);
    return overlap.start < overlap.end && !eligible(s);
  }) ?? null;
  return {source: ticks.find(eligible) ?? m1, m1, partialTicks: partial !== null, partial};
}
