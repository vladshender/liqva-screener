import { describe, expect, it } from 'vitest';
import type { Series } from '../api/v2';
import { inspectorQuery, navigationSearch, readNavigation } from './navigation';

// Tiny typed client fixture: no product dataset or capability is manufactured here.
const datasets = [
  { series_id: 'spot-id', market: 'spot', feed: 'raw', from_us: '1794873600000000' },
  { series_id: 'perp-id', market: 'usd_m_perpetual', feed: 'raw', from_us: '1794873600000000' },
] as Series[];

describe('query navigation boundary', () => {
  it('roundtrips a saved research UUID and preserves Inspector selection/range', () => {
    const route = readNavigation('?view=research&run=6e269b75-c5c6-475b-8d83-0c38d0f05dc7&spot=spot-id&perp=perp-id', datasets);
    expect(route.view).toBe('research'); expect(route.invalidRun).toBe(false);
    expect(readNavigation(navigationSearch(route), datasets)).toEqual(route);
    expect(navigationSearch({...route, view: 'data'})).not.toContain('run=');
  });
  it.each(['', '../store', 'not-a-uuid', '6E269B75-c5c6-475b-8d83-0c38d0f05dc7', '6e269b75-c5c6-475b-8d83-0c38d0f05dc7&run=duplicate'])('rejects invalid/ambiguous run URL %s', run => {
    const route = readNavigation('?view=research&run=' + run, datasets);
    expect(route.runId).toBeNull(); expect(route.invalidRun).toBe(true); expect(navigationSearch(route)).not.toContain('run=');
  });
  it('restores the legacy Inspector alias and retains independent market identities', () => {
    const route = readNavigation('?view=lab&spot=spot-id&perp=perp-id&from_us=1794873600000000&to_us=1794873900000000&tf=5m', datasets);
    expect(route.view).toBe('inspector'); expect(route.selection).toEqual({ spot: 'spot-id', usd_m_perpetual: 'perp-id' });
    expect(route.query).toEqual({ start: '1794873600000000', end: '1794873900000000', tf: '5m' });
    expect(readNavigation(navigationSearch(route), datasets)).toEqual(route);
  });
  it('preserves an explicitly unselected counterpart across reload', () => {
    expect(readNavigation('?view=inspector&perp=', datasets).selection.usd_m_perpetual).toBe('');
  });
  it('allows only existing market-specific selections and known views', () => {
    const route = readNavigation('?view=https://example.com&spot=perp-id&perp=../../store&token=secret', datasets);
    expect(route.view).toBe('data'); expect(route.selection).toEqual({ spot: 'spot-id', usd_m_perpetual: 'perp-id' });
    expect(navigationSearch(route)).not.toMatch(/secret|token|example|store/);
  });
  it.each([
    ['1794873600000001', '1794873900000000', '1m'],
    ['9007199254740993', '9007199254740994', '1m'],
    ['1794873600000000', '1794873600000000', '1m'],
    ['1794873600000000', '1794960000000000', '1s'],
    ['1794873600000000', '1795046400000000', '1m'],
  ])('rejects unsafe/unbounded intervals %s %s %s', (start, end, tf) => {
    expect(inspectorQuery(start, end, tf)).toBeNull();
    const route = readNavigation('?' + new URLSearchParams({ from_us: start, to_us: end, tf }), datasets);
    expect(route.query).toEqual({ start: '1794873600000000', end: '1794874500000000', tf: '1m' });
  });
});
