import type { Bar, Metric } from '../../api/client';
import type { UTCTimestamp } from 'lightweight-charts';

export type ChartRow = Pick<Bar, 'start_us' | 'end_us' | 'open' | 'high' | 'low' | 'close' |
  'volume_base' | 'delta_base' | 'delta_percent' | 'cvd_base' | 'segment_id' | 'partial_start'> &
  { quality: Pick<Bar['quality'], 'coverage'> };

export function seconds(us: string): UTCTimestamp {
  const n = BigInt(us);
  if (n % 1000000n || n < 0n || n >= 4102444800000000n) throw Error('plot_time');
  return Number(n / 1000000n) as UTCTimestamp;
}
function normalized(value: string): string { return (value.includes('.') ? value.replace(/0+$/, '').replace(/\.$/, '') : value).replace(/^-0$/, '0'); }
export function plotValue(value: string): number {
  const n = Number(value);
  if (!Number.isFinite(n) || Math.abs(n) > 1e30) throw Error('plot_range');
  return n;
}
export function safePlot(rows: ChartRow[]): boolean {
  try {
    const fields = ['open', 'high', 'low', 'close', 'volume_base', 'delta_base', 'cvd_base'] as const satisfies readonly Metric[];
    for (const field of fields) {
      let previous: string | null = null;
      for (const bar of rows) {
        seconds(bar.start_us);
        const value = bar[field];
        if (value !== null) {
          const n = plotValue(value);
          if (previous !== null && plotValue(previous) === n && normalized(previous) !== normalized(value)) return false;
          previous = value;
        }
      }
    }
    // Every OHLC pair, including open/close, must preserve exact distinctions.
    for (const bar of rows) {
      const prices = [bar.open, bar.high, bar.low, bar.close].filter((v): v is string => v !== null);
      for (let i = 0; i < prices.length; i++) for (let j = i + 1; j < prices.length; j++)
        if (plotValue(prices[i]) === plotValue(prices[j]) && normalized(prices[i]) !== normalized(prices[j])) return false;
    }
    return true;
  } catch { return false; }
}
export function segments<T extends Pick<ChartRow, 'cvd_base' | 'segment_id'>>(rows: T[]): T[][] {
  const result: T[][] = [];
  let last: string | null = null;
  for (const bar of rows) {
    if (bar.cvd_base === null || bar.segment_id === null) { last = null; continue; }
    if (last !== bar.segment_id) result.push([]);
    result[result.length - 1].push(bar);
    last = bar.segment_id;
  }
  return result;
}
export function utc(us: string): string { return new Date(Number(BigInt(us) / 1000n)).toISOString().replace('.000Z', 'Z'); }
export function localTime(us: string): string {
  return new Intl.DateTimeFormat('uk-UA', { timeZone: 'Europe/Kyiv', dateStyle: 'short', timeStyle: 'long' }).format(new Date(Number(BigInt(us) / 1000n)));
}
