import { describe, expect, it } from 'vitest';
import { horizon, percentage, readableUtc, utc } from './presentation';

describe('saved study presentation', () => {
  it.each([
    ['-0.000155435359', '−0,0155%'],
    ['0.000369775282', '+0,037%'],
    ['0.000000000000', '0%'],
    ['-0.000000000000', '0%'],
    ['0.000000000001', '+0,0000000001%'],
    ['-0.000000000001', '−0,0000000001%'],
    ['0.000000500000', '+0,0001%'],
    ['0.999999999999', '+100%'],
    ['99999999999999999999.000000000001', '+9999999999999999999900%'],
    [null, 'Недоступно'],
  ])('presents %s without binary rounding or a false zero', (value, label) => {
    expect(percentage(value)).toBe(label);
  });

  it('preserves fractional horizons and exact UTC details', () => {
    expect(horizon('180000000')).toBe('3 хв');
    expect(horizon('61000007')).toBe('1 хв 1,000007 с');
    expect(horizon('1')).toBe('0,000001 с');
    expect(readableUtc('1532131200000000')).toBe('21.07.2018, 00:00');
    expect(readableUtc('1532131201000001')).toBe('21.07.2018, 00:00:01');
    expect(utc('1532131201000001')).toBe('2018-07-21T00:00:01.000001Z');
  });
});
