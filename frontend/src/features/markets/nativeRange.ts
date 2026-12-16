import type { NativeDataset } from '../../api/native';
import { nativeRange } from '../../api/nativeBars';

export function nativeInputUs(value: string): string {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) throw Error('invalid_date');
  const instant = new Date(value + ':00Z');
  if (!Number.isFinite(instant.getTime()) || instant.toISOString().slice(0, 16) !== value) throw Error('invalid_date');
  return (BigInt(instant.getTime()) * 1000n).toString();
}

export function initialNativeRange(dataset: NativeDataset) {
  for (const day of Object.keys(dataset.manifest.partitions).sort()) {
    const start = nativeInputUs(day + 'T00:00');
    const range = nativeRange(start, (BigInt(start) + 30n * 60000000n).toString(), '1m');
    if (range) return range;
  }
  return null;
}
