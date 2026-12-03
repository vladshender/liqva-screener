import type { Market, Series, TF } from '../api/v2';

export type InspectorQuery = { start: string; end: string; tf: TF };
export type Navigation = { view: 'data' | 'inspector' | 'research'; runId: string | null; invalidRun: boolean; selection: Record<Market, string>; query: InspectorQuery };

export function inspectorQuery(start: string, end: string, tf: string): InspectorQuery | null {
  if (!['1m', '5m', '15m'].includes(tf) || !/^[0-9]{16}$/.test(start) || !/^[0-9]{16}$/.test(end)) return null;
  const width = { '1m': 60000000n, '5m': 300000000n, '15m': 900000000n }[tf as TF];
  if (BigInt(start) < 1735689600000000n || BigInt(end) > 4102444800000000n || BigInt(start) >= BigInt(end) || BigInt(start) % width || BigInt(end) % width || (BigInt(end) - BigInt(start)) / width > 2000n) return null;
  return { start, end, tf: tf as TF };
}

export function readNavigation(search: string, datasets: Series[]): Navigation {
  const params = new URLSearchParams(search);
  const select = (market: Market, key: string) => params.get(key) === '' ? '' :
    datasets.find(s => s.market === market && s.series_id === params.get(key))?.series_id ??
    datasets.find(s => s.market === market && s.feed === 'raw')?.series_id ?? '';
  const selection = { spot: select('spot', 'spot'), usd_m_perpetual: select('usd_m_perpetual', 'perp') };
  const initial = datasets.find(s => s.series_id === selection.spot)?.from_us ?? datasets.find(s => s.series_id === selection.usd_m_perpetual)?.from_us ?? '1735689600000000';
  const fallback = { start: initial, end: (BigInt(initial) + 15n * 60000000n).toString(), tf: '1m' as TF };
  const rawRun = params.get('run');
  const runId = rawRun && /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(rawRun) && params.getAll('run').length === 1 ? rawRun : null;
  return { view: params.get('view') === 'research' ? 'research' : ['lab', 'inspector'].includes(params.get('view') ?? '') ? 'inspector' : 'data',
    runId, invalidRun: params.has('run') && runId === null, selection,
    query: inspectorQuery(params.get('from_us') ?? fallback.start, params.get('to_us') ?? fallback.end, params.get('tf') ?? '1m') ?? fallback };
}

// Only validated research identity belongs in history. Hashes and arbitrary query fields never do.
export function navigationSearch(state: Navigation): string {
  return '?' + new URLSearchParams({ view: state.view, ...(state.view === 'research' && state.runId ? { run: state.runId } : {}), spot: state.selection.spot, perp: state.selection.usd_m_perpetual,
    from_us: state.query.start, to_us: state.query.end, tf: state.query.tf });
}

export function consumeStartupToken(): string | null {
  const token = new URLSearchParams(location.hash.slice(1)).get('token');
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  return token;
}
