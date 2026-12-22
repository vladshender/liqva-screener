import { describe, expect, it } from 'vitest';
import { horizon, percentage, readableUtc, runParameters, sharePercentage, utc } from './presentation';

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

  it.each([
    ['0.567164179104', '56,7%'], ['0.432835820896', '43,3%'], ['1.000000000000', '100,0%'], ['0.000000000000', '0,0%'],
    ['0.000976562500', '0,1%'], ['0.333500000000', '33,4%'], ['0.333499999999', '33,3%'], ['0.999999999999', '100,0%'],
  ])('shows the share %s with one decimal', (value, label) => {
    expect(sharePercentage(value)).toBe(label);
  });

  it('tells two similar runs apart by rule, inclusive period and horizons', () => {
    const us = (iso: string) => String(BigInt(Date.parse(iso + 'Z')) * 1000n);
    const run = {rule: 'bearish' as const, start_us: us('2025-01-13T00:00'), end_us: us('2025-01-26T00:00'),
      horizons_us: ['1800000000', '7200000000']};
    expect(runParameters(run)).toBe('FVG Bearish · 13.01–25.01.2025 · через 30 хв, 2 год');
    expect(runParameters({...run, rule: 'high', start_us: us('2024-12-30T00:00')}))
      .toBe('Swing High · 30.12.2024–25.01.2025 · через 30 хв, 2 год');
    expect(runParameters({...run, end_us: us('2025-01-14T00:00')})).toBe('FVG Bearish · 13.01.2025 · через 30 хв, 2 год');
  });

  it('preserves fractional horizons and exact UTC details', () => {
    expect(horizon('180000000')).toBe('3 хв');
    expect(horizon('61000007')).toBe('1 хв 1,000007 с');
    expect(horizon('1')).toBe('0,000001 с');
    expect(['0', '1800000000', '3600000000', '14400000000', '5400000000', '3601000000', '90000000000'].map(horizon))
      .toEqual(['0 с', '30 хв', '1 год', '4 год', '1 год 30 хв', '1 год 1 с', '25 год']);
    expect(readableUtc('1532131200000000')).toBe('21.07.2018, 00:00');
    expect(readableUtc('1532131201000001')).toBe('21.07.2018, 00:00:01');
    expect(utc('1532131201000001')).toBe('2018-07-21T00:00:01.000001Z');
  });
});
