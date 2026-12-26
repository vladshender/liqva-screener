import { describe, expect, it } from 'vitest';
import type { Series } from '../api/v2';
import { inspectorQuery, navigationSearch, readNavigation, withStudyJob } from './navigation';
import { nativeInputUs } from '../features/markets/nativeRange';
import { seconds } from '../features/markets/plot';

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

describe('the section an address opens', () => {
  const id = '6e269b75-c5c6-475b-8d83-0c38d0f05dc7';
  it.each([
    ['', 'research', 'hypothesis'], ['?', 'research', 'hypothesis'],
    // Everything below was in use before the menu had changed.
    ['?view=data', 'data', 'events'], ['?view=research', 'research', 'events'], [`?view=research&run=${id}`, 'research', 'events'],
    [`?view=research&run=${id}&run_format=streamed`, 'research', 'events'], [`?view=research&job=${id}`, 'research', 'events'],
    ['?view=research&tab=events', 'research', 'events'], ['?view=research&tab=hypothesis', 'research', 'hypothesis'],
    [`?view=research&tab=hypothesis&hypothesis_run=${id}`, 'research', 'hypothesis'], [`?view=research&tab=hypothesis&hypothesis_job=${id}`, 'research', 'hypothesis'],
    ['?view=lab', 'inspector', 'events'], ['?view=inspector', 'inspector', 'events'], ['?view=journal', 'data', 'events'], ['?spot=spot-id', 'data', 'events'],
  ])('%s → %s, %s', (search, view, tab) => {
    const route = readNavigation(search, datasets);
    expect([route.view, route.tab, route.hypothesis.invalid]).toEqual([view, tab, false]);
  });
});

describe('native chart history', () => {
  const start = nativeInputUs('2018-07-21T00:00'), end = nativeInputUs('2018-07-21T00:30');
  const ref = { series_id: 's2_' + 'a'.repeat(64), revision_id: '45a6f41b-044e-4c4c-9141-1f9d5582ecc8' };
  const params = new URLSearchParams({ view: 'inspector', mode: 'native', native_series: ref.series_id,
    native_revision: ref.revision_id, native_from_us: start, native_to_us: end, native_tf: '1m', spot: 'spot-id', perp: '' });
  it('roundtrips the historical epoch, exact revision and legacy selection independently', () => {
    const route = readNavigation(params.toString(), datasets);
    expect(route.native).toEqual({ kind: 'native', ref, range: { start, end, tf: '1m' } });
    expect(readNavigation(navigationSearch(route), datasets)).toEqual(route);
    expect(route.selection).toEqual({ spot: 'spot-id', usd_m_perpetual: '' });
    expect(inspectorQuery(start, end, '1m')).toBeNull();
    expect(seconds(start)).toBe(1532131200);
    expect(seconds('0')).toBe(0);
    expect(() => seconds('4102444800000000')).toThrow();
    expect(() => nativeInputUs('2018-02-30T00:00')).toThrow();
  });
  it.each(['native_revision', 'native_series', 'native_from_us', 'native_tf', 'mode'])('does not fall back on missing or duplicated %s', key => {
    const missing = new URLSearchParams(params); missing.delete(key);
    expect(readNavigation(missing.toString(), datasets).native).toEqual({ kind: 'invalid' });
    const duplicate = new URLSearchParams(params); duplicate.append(key, params.get(key)!);
    expect(readNavigation(duplicate.toString(), datasets).native).toEqual({ kind: 'invalid' });
  });
});

describe('hypothesis tab', () => {
  const run = '6e269b75-c5c6-475b-8d83-0c38d0f05dc7', compare = '0b2f4a52-7d0e-4a35-9a5e-5f0f4d1c2b3a', job = '45a6f41b-044e-4c4c-9141-1f9d5582ecc8';
  it('opens on events and roundtrips the tab, the result and the run in progress', () => {
    expect(readNavigation('?view=research', datasets)).toMatchObject({tab: 'events', hypothesis: {run: null, compare: null, job: null, invalid: false}});
    for (const query of ['', '&hypothesis_run=' + run, '&hypothesis_job=' + job, `&hypothesis_run=${run}&hypothesis_job=${job}`,
      `&hypothesis_run=${run}&hypothesis_view=trades`, `&hypothesis_run=${run}&hypothesis_view=trades&hypothesis_job=${job}`,
      `&hypothesis_run=${run}&hypothesis_compare=${compare}`, `&hypothesis_run=${run}&hypothesis_compare=${compare}&hypothesis_job=${job}`]) {
      const route = readNavigation('?view=research&tab=hypothesis' + query, datasets);
      expect(route).toMatchObject({tab: 'hypothesis', hypothesis: {run: query.includes('_run') ? run : null, compare: query.includes('_compare') ? compare : null, cases: query.includes('_view'), job: query.includes('_job') ? job : null, invalid: false}});
      expect(navigationSearch(route)).toContain('?view=research&tab=hypothesis' + query + '&spot=');
      expect(readNavigation(navigationSearch(route), datasets)).toEqual(route);
    }
  });
  it('has a page of all runs, beside a run in progress too', () => {
    for (const query of ['&hypothesis_view=runs', '&hypothesis_view=runs&hypothesis_job=' + job]) {
      const route = readNavigation('?view=research&tab=hypothesis' + query, datasets);
      expect(route.hypothesis).toEqual({run: null, compare: null, cases: false, runs: true, job: query.includes('_job') ? job : null, invalid: false});
      expect(navigationSearch(route)).toContain('?view=research&tab=hypothesis' + query + '&spot=');
      expect(readNavigation(navigationSearch(route), datasets)).toEqual(route);
    }
  });
  it.each(['tab=hypothesis&hypothesis_run=x', `tab=hypothesis&hypothesis_run=${run}&hypothesis_run=${run}`, 'tab=hypothesis&hypothesis_job=', `tab=hypothesis&hypothesis_run=${run}&hypothesis_job=x`,
    'tab=hypothesis&tab=hypothesis', 'tab=zones', `hypothesis_run=${run}`, `tab=events&hypothesis_job=${job}`,
    `tab=hypothesis&hypothesis_compare=${compare}`, `tab=hypothesis&hypothesis_run=${run}&hypothesis_compare=${run}`, `tab=hypothesis&hypothesis_run=${run}&hypothesis_compare=x`,
    'tab=hypothesis&hypothesis_view=trades', `tab=hypothesis&hypothesis_run=${run}&hypothesis_view=runs`, 'tab=hypothesis&hypothesis_view=runs&hypothesis_view=runs', `tab=hypothesis&hypothesis_run=${run}&hypothesis_view=list`, `tab=hypothesis&hypothesis_run=${run}&hypothesis_view=trades&hypothesis_view=trades`,
    `tab=hypothesis&hypothesis_run=${run}&hypothesis_compare=${compare}&hypothesis_view=trades`, 'hypothesis_view=trades',
    `tab=hypothesis&hypothesis_run=${run}&hypothesis_compare=${compare}&hypothesis_compare=${compare}`])('refuses the whole link %s', query => {
    const route = readNavigation('?view=research&' + query, datasets);
    expect(route).toMatchObject({tab: 'hypothesis', hypothesis: {run: null, compare: null, job: null, invalid: true}});
    expect(navigationSearch(route)).not.toMatch(/hypothesis_/);
  });
  it('leaves the Study addresses as they were', () => {
    const search = `?view=research&run=${run}&run_format=streamed&spot=spot-id&perp=perp-id&from_us=1794873600000000&to_us=1794874500000000&tf=1m`;
    expect(navigationSearch(readNavigation(search, datasets))).toBe(search);
    expect(withStudyJob('?view=research&tab=hypothesis', `?view=research&job=${job}&job_format=streamed&tf=1m`)).toBe(`?view=research&tab=hypothesis&job=${job}&job_format=streamed`);
    expect(withStudyJob('?view=research', '?view=research&tf=1m')).toBe('?view=research');
  });
});
