import { expect, it } from 'vitest';
import { rangeCoverage } from './presentation';
import { importRecovery } from '../import/Data';
import type { Bar } from '../../api/client';

const row = (coverage: Bar['quality']['coverage'], quality_reasons: string[] = []) => ({ quality: { coverage }, quality_reasons }) as Bar;
it('counts unavailable union once and preserves overlapping unknown/excluded reasons', () => {
  expect(rangeCoverage([row('complete'), row('recovered'), row('unknown', ['unknown']), row('excluded', ['excluded', 'unknown']), row('excluded', ['excluded'])]))
    .toEqual({ total: 5, verified: 2, unavailable: 3, unknown: 2, excluded: 2 });
  expect(rangeCoverage([])).toEqual({ total: 0, verified: 0, unavailable: 0, unknown: 0, excluded: 0 });
});
it('offers import retry only when the actual cause permits it', () => {
  for (const code of ['revision_unavailable', 'identity_conflict', 'coverage_regression', 'source_changed', 'validation_failed', 'unrecognized_failure'])
    expect(importRecovery(code).retry).toBe(false);
  expect(importRecovery('disk_free_floor')).toEqual({ message: expect.stringContaining('Усуньте причину'), retry: true });
  expect(importRecovery(null).retry).toBe(true);
  expect(importRecovery('cancelled').retry).toBe(true);
  expect(importRecovery('process_interrupted')).toEqual({ message: expect.stringContaining('Попередній процес імпорту перервано'), retry: true });
});
