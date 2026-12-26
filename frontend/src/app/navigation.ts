import type { Market, Series, TF } from '../api/v2';
import { nativeRevisionPath, type NativeReference } from '../api/native';
import { nativeRange, type NativeRange } from '../api/nativeBars';
import type { StudyFormat } from '../features/research/studyIntent';

export type InspectorQuery = { start: string; end: string; tf: TF };
export type NativeInspectorRoute = { kind: 'native'; ref: NativeReference; range: NativeRange } | { kind: 'invalid' };
export type ResearchTab = 'events' | 'hypothesis';
/** `compare` is the second saved run: it is shown next to `run` and means nothing without it. `cases` is the list of the one run; `runs` is the page of all of them. */
export type HypothesisRoute = { run: string | null; compare: string | null; cases: boolean; runs: boolean; job: string | null; invalid: boolean };
export const noHypothesis: HypothesisRoute = { run: null, compare: null, cases: false, runs: false, job: null, invalid: false };
export type Navigation = { view: 'data' | 'inspector' | 'research'; runId: string | null; runFormat: StudyFormat; invalidRun: boolean; selection: Record<Market, string>; query: InspectorQuery; native: NativeInspectorRoute | null; tab: ResearchTab; hypothesis: HypothesisRoute };

const nativeKeys = ['mode', 'native_series', 'native_revision', 'native_from_us', 'native_to_us', 'native_tf'] as const;
function readNative(params: URLSearchParams): NativeInspectorRoute | null {
  if (!nativeKeys.some(key => params.has(key))) return null;
  if (params.get('mode') !== 'native' || nativeKeys.some(key => params.getAll(key).length !== 1)) return { kind: 'invalid' };
  const ref = { series_id: params.get('native_series')!, revision_id: params.get('native_revision')! };
  const range = nativeRange(params.get('native_from_us')!, params.get('native_to_us')!, params.get('native_tf')!);
  try {
    nativeRevisionPath(ref.series_id, ref.revision_id);
    return range ? { kind: 'native', ref, range } : { kind: 'invalid' };
  } catch { return { kind: 'invalid' }; }
}

const uuidPattern = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
/** One unusable parameter invalidates the whole link: the page must not guess which run was meant. */
function readHypothesis(params: URLSearchParams): { tab: ResearchTab; hypothesis: HypothesisRoute } {
  const tab = params.getAll('tab'), run = params.getAll('hypothesis_run'), compare = params.getAll('hypothesis_compare'), job = params.getAll('hypothesis_job'), view = params.getAll('hypothesis_view');
  if (!run.length && !compare.length && !job.length && !view.length && (!tab.length || tab.length === 1 && tab[0] === 'events')) return { tab: 'events', hypothesis: noHypothesis };
  const valid = tab.length === 1 && tab[0] === 'hypothesis' && [run, compare, job].every(ids => !ids.length || ids.length === 1 && uuidPattern.test(ids[0])) &&
    (!compare.length || run.length === 1 && run[0] !== compare[0]) && (!view.length || view.length === 1 && !compare.length && (run.length ? view[0] === 'trades' : view[0] === 'runs'));
  return { tab: 'hypothesis', hypothesis: valid ? { run: run[0] ?? null, compare: compare[0] ?? null, cases: view[0] === 'trades', runs: view[0] === 'runs', job: job[0] ?? null, invalid: false } : { ...noHypothesis, invalid: true } };
}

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
  const format = params.getAll('run_format');
  const runId = rawRun && uuidPattern.test(rawRun) && params.getAll('run').length === 1 &&
    (format.length === 0 || (format.length === 1 && format[0] === 'streamed')) ? rawRun : null;
  // The bare address is where the work starts; any other one opens what it always did.
  const start = !params.size;
  const view = start || params.get('view') === 'research' ? 'research' : ['lab', 'inspector'].includes(params.get('view') ?? '') ? 'inspector' : 'data';
  return { view, ...(start ? { tab: 'hypothesis' as const, hypothesis: noHypothesis } : readHypothesis(params)), native: view === 'inspector' ? readNative(params) : null,
    runId, runFormat: format[0] === 'streamed' ? 'streamed' : 'legacy',
    invalidRun: (params.has('run') || params.has('run_format')) && runId === null, selection,
    query: inspectorQuery(params.get('from_us') ?? fallback.start, params.get('to_us') ?? fallback.end, params.get('tf') ?? '1m') ?? fallback };
}

function nativeInspectorParams(ref: NativeReference, range: NativeRange) {
  return {mode: 'native', native_series: ref.series_id, native_revision: ref.revision_id,
    native_from_us: range.start, native_to_us: range.end, native_tf: range.tf};
}

export function nativeInspectorSearch(ref: NativeReference, range: NativeRange): string {
  return '?' + new URLSearchParams({view: 'inspector', ...nativeInspectorParams(ref, range)});
}

// Store validated route identities and ranges only.
export function navigationSearch(state: Navigation): string {
  const route = state.view === 'inspector' ? state.native : null;
  const native: Record<string, string> = route?.kind === 'native' ? nativeInspectorParams(route.ref, route.range)
    : route?.kind === 'invalid' ? { mode: 'native' } : {};
  const { run, compare, cases, runs, job } = state.hypothesis;
  const research: Record<string, string> = state.view !== 'research' ? {} : state.tab === 'hypothesis' ?
    { tab: 'hypothesis', ...(run ? { hypothesis_run: run, ...(compare ? { hypothesis_compare: compare } : cases ? { hypothesis_view: 'trades' } : {}) } : runs ? { hypothesis_view: 'runs' } : {}), ...(job ? { hypothesis_job: job } : {}) } : state.runId ?
    { run: state.runId, ...(state.runFormat === 'streamed' ? {run_format: 'streamed'} : {}) } : {};
  return '?' + new URLSearchParams({ view: state.view, ...native, ...research, spot: state.selection.spot, perp: state.selection.usd_m_perpetual,
    from_us: state.query.start, to_us: state.query.end, tf: state.query.tf });
}

/** Study keeps its own job link in the address; moving around the Hypothesis tab must not drop it. */
export function withStudyJob(search: string, current: string): string {
  const params = new URLSearchParams(search), from = new URLSearchParams(current);
  for (const key of ['job', 'job_format']) for (const value of from.getAll(key)) params.append(key, value);
  return '?' + params;
}

export function consumeStartupToken(): string | null {
  const token = new URLSearchParams(location.hash.slice(1)).get('token');
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  return token;
}
