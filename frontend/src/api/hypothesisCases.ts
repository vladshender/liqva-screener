import { integer, request, text } from './client';
import { contextStates, type LayerTimeframe } from './hypotheses';
import { tradeEnds } from './hypothesisTrades';
import { array, one, pattern, shape, uuid } from './native';
import { between, count, fail, nullable, pointUnits, unique, type Parser } from './wire';

/** Rows of one page, always the most that the server gives. */
export const CASES_PAGE = 50;
/** The first page of the largest runs reads every event of the run. */
const TIMEOUT = 120_000;
const groups = ['trade', 'no_trade', 'entered', 'no_entry'] as const;
export type CaseGroup = typeof groups[number];
/** Setups, plans and their reasons are named by ids: what an id means is known by the catalogue. */
const id = pattern(/^[a-z][a-z0-9_]{0,63}$/), step = nullable(id);
const price = pattern(/^(0|[1-9]\d{0,8})(\.\d{1,8})?$/), pips = pattern(/^-?\d{1,9}\.\d{4}$/), inR = pattern(/^-?\d{1,9}\.\d{12}$/);
const year = between(1970, 9999), flag = one(true, false);
/** UTC, and the clock of the server at the same moment. */
const moment = shape({us: integer, server: pattern(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/)});
export type Moment = ReturnType<typeof moment>;
const zone = nullable(shape({lower: price, upper: price}));
const side = shape({end: one(...tradeEnds), at: moment, price: nullable(price), r: nullable(inR), doubtful: flag});
const row = shape({
  candidate: text, group: one(...groups), step, reason: id, at: moment, level: nullable(price), zone, pivot: nullable(moment),
  window: nullable(shape({start: moment, end: moment})),
  entry: nullable(shape({at: moment, price: nullable(price), stop: nullable(price), target: nullable(price), stop_pips: nullable(pips), spread_pips: nullable(pips)})),
  trade: nullable(shape({gross: side, net: nullable(side), nights: count})),
  steps: array(shape({state: id, candle: moment, known: moment, close: nullable(price)}), 20),
  layers: nullable(array(shape({timeframe_s: between(1, 10_000_000) as Parser<LayerTimeframe>, condition: id, state: one(...contextStates)}), 2)),
  // The winner of a shared entry; one that formed before the period may be in no journal.
  merged_into: nullable(shape({listed: flag, level: nullable(price), zone})), repeated: flag,
});
export type CaseRow = ReturnType<typeof row>;
export type CaseSide = ReturnType<typeof side>;
const counted = shape({group: one(...groups), step, reason: id, year, cases: between(1, 1_000_000_000)});
export type CaseCount = ReturnType<typeof counted>;
const answer = shape({data: shape({
  groups: array(one(...groups), 3), after_spread: nullable(flag), server: text, counts: array(counted, 10_000), group: one(...groups),
  total: count, offset: count, rows: array(row, CASES_PAGE), next_cursor: nullable(text),
}), meta: shape({request_id: uuid, truncated: one(false)})});
export type CasesPage = ReturnType<typeof answer>['data'];

/** What a page is asked by; without a group it is the first one of the run. */
export interface CaseFilter { group: CaseGroup | null; step: string | null; reason: string | null; year: number | null; order?: CaseOrder }
/** Trades by the result that the list shows; without it every list goes by time. */
export type CaseOrder = 'worst' | 'best' | null;
export const matches = (of: Pick<CaseCount, 'group' | 'step' | 'reason'>, filter: CaseFilter) =>
  (filter.group === null || of.group === filter.group) && (filter.step === null || of.step === filter.step) && (filter.reason === null || of.reason === filter.reason);

export function parseHypothesisCases(value: unknown, asked: CaseFilter): CasesPage {
  const {data} = answer(value), {counts, rows, total, offset} = data, filter = {...asked, group: asked.group ?? data.groups[0]};
  const trades = data.groups.includes('trade');
  if (!unique(data.groups) || data.group !== filter.group || !data.groups.includes(data.group) || trades !== (data.after_spread !== null) ||
    counts.some(c => !data.groups.includes(c.group)) || !unique(counts.map(c => [c.group, c.step, c.reason, c.year].join()))) fail();
  // The number of rows, the pages and the counts of the filter are one thing.
  const found = counts.filter(c => matches(c, filter) && (filter.year === null || c.year === filter.year)).reduce((sum, c) => sum + c.cases, 0);
  if (total !== found || rows.length !== Math.min(CASES_PAGE, Math.max(0, total - offset)) || (data.next_cursor === null) !== (offset + rows.length >= total)) fail();
  const shown = ({trade}: CaseRow) => (data.after_spread ? trade?.net : trade?.gross)?.r ?? null;
  /** The next one may stand here: an unknown result is always after the known ones. */
  const inOrder = (before: CaseRow, next: CaseRow) => {
    if (!asked.order) return BigInt(before.at.us) <= BigInt(next.at.us);
    const [a, b] = [shown(before), shown(next)];
    return b === null || a !== null && (asked.order === 'worst' ? pointUnits(a) <= pointUnits(b) : pointUnits(a) >= pointUnits(b));
  };
  rows.forEach((of, i) => {
    if (!matches(of, filter) || i > 0 && !inOrder(rows[i - 1], of) || (of.trade !== null) !== (of.group === 'trade') ||
      (of.entry === null) !== (of.group === 'no_entry') || (of.step === null) === (of.group === 'no_entry') ||
      of.merged_into && of.merged_into.listed !== (of.merged_into.level !== null || of.merged_into.zone !== null) || of.trade && (data.after_spread ? of.trade.net : of.trade.gross)?.end !== of.reason) fail();
  });
  return data;
}
export async function hypothesisCases(run: string, filter: CaseFilter, cursor: string | null, signal: AbortSignal): Promise<CasesPage> {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries({...filter, cursor})) if (value != null) query.set(name, String(value));
  const asked = query.size ? `?${query}` : '';
  return parseHypothesisCases(await request(`/research/hypotheses/history/${uuid(run)}/cases${asked}`, signal, undefined, undefined, 'v2', TIMEOUT), filter);
}
