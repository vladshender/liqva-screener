import { describe, expect, it } from 'vitest';
import { observedUtc } from './NativeData';

describe('observed UTC display', () => {
  it('preserves microseconds in the readable representation', () => {
    expect(observedUtc('1735689600123456')).toBe('2025-01-01T00:00:00.123456Z');
    expect(observedUtc('0')).toBe('1970-01-01T00:00:00.000000Z');
  });
  it('falls back to the original exact value when invalid or outside display range', () => {
    expect(observedUtc('9007199254740993123456')).toBe('UTC µs 9007199254740993123456');
    expect(observedUtc('not-a-time')).toBe('UTC µs not-a-time');
  });
});
