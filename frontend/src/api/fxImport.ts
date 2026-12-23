import { integer, request, text } from './client';
import { fxSeriesRef, fxSymbol } from './fxSeries';
import { array, hash, one, pattern, shape, uuid } from './native';

const fail = (): never => { throw Error('invalid_response'); };
type Parser<T> = (value: unknown) => T;
const nullable = <T>(parse: Parser<T>): Parser<T | null> => v => v === null ? null : parse(v);
const rows = (v: unknown) => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0 ? v : fail();
const nonempty = (v: unknown) => text(v).trim() ? text(v) : fail();
const code = pattern(/^[a-z][a-z0-9_]{0,63}$/);
const wall = pattern(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
const unwrap = (value: unknown) =>
  shape({data: (v: unknown) => v, meta: shape({request_id: uuid, truncated: one(false)})})(value).data;

// ---- the folder
const parseFile = shape({
  file_id: nullable(hash), name: nonempty, size: integer, reason: nullable(one('link', 'size', 'name', 'symbol', 'unreadable')),
  symbol: nullable(fxSymbol), start: nullable(wall), end: nullable(wall), sha256: nullable(hash),
  reserved: one(true, false), loaded: array(nonempty, 100),
});
type AnyFile = ReturnType<typeof parseFile>;
/** A file that can be chosen has all of its facts; any other has none of them, only the reason. */
export type ImportFile = AnyFile & {file_id: string; symbol: string; start: string; end: string; sha256: string; reason: null};
export type RefusedFile = AnyFile & {reason: string};
export const canImport = (file: AnyFile): file is ImportFile => file.reason === null;
export const cannotImport = (file: AnyFile): file is RefusedFile => file.reason !== null;

export function parseListing(value: unknown) {
  const listing = shape({folder: one('ready', 'unconfigured', 'unavailable'), servers: array(nonempty, 100), files: array(parseFile)})(unwrap(value));
  const ids = listing.files.filter(canImport).map(f => f.file_id);
  if (new Set(ids).size !== ids.length || listing.folder !== 'ready' && listing.files.length > 0 || listing.files.some(f =>
    [f.file_id, f.symbol, f.start, f.end, f.sha256].some(fact => (fact === null) !== (f.reason !== null)) ||
    f.loaded.some(server => !listing.servers.includes(server)))) fail();
  return listing;
}
export type Listing = ReturnType<typeof parseListing>;

// ---- the job
const parseReceipt = shape({added_rows: nullable(rows), overlap_rows: nullable(rows), closed_rows: rows, volume_rows: rows, source_rows: nullable(rows),
  series_id: fxSeriesRef.series_id, revision_id: nullable(uuid), manifest_sha256: nullable(hash)});
const parseProblem = shape({code, row: nullable(rows), time_us: nullable(integer)});
export type ImportProblem = ReturnType<typeof parseProblem>;
const parseRow = shape({file_id: hash, name: nonempty, symbol: fxSymbol, sha256: hash,
  state: one('waiting', 'importing', 'imported', 'unchanged', 'failed', 'cancelled'), result: nullable(parseReceipt), error: nullable(parseProblem)});
export type ImportRow = ReturnType<typeof parseRow>;
const parseJobFields = shape({job_id: uuid, state: one('running', 'cancel_requested', 'cancelled', 'finished'), server: nonempty, files: array(parseRow, 1000)});
export type ImportJob = ReturnType<typeof parseJobFields>;
export const isOver = (job: ImportJob) => job.state === 'cancelled' || job.state === 'finished';

export function parseImportJob(value: unknown): ImportJob | null {
  const job = shape({job: nullable(parseJobFields)})(unwrap(value)).job;
  if (job && (!job.files.length || job.files.some(({state, result, error}) =>
    (result !== null) !== (state === 'imported' || state === 'unchanged') || (error !== null) !== (state === 'failed') ||
    state === 'imported' && [result!.added_rows, result!.overlap_rows, result!.source_rows, result!.revision_id, result!.manifest_sha256].includes(null) ||
    isOver(job) && (state === 'waiting' || state === 'importing')))) fail();
  return job;
}

// ---- requests
const base = '/fx/m1-import';
export async function importFiles(signal: AbortSignal) {
  return parseListing(await request(base + '/files', signal, undefined, undefined, 'v2'));
}
export async function importJob(signal: AbortSignal) {
  return parseImportJob(await request(base + '/job', signal, undefined, undefined, 'v2'));
}
const known = (job: ImportJob | null) => job ?? fail();
export async function startImport(server: string, file_ids: string[], key: string) {
  return known(parseImportJob(await request(base + '/jobs', undefined, {server, file_ids}, uuid(key), 'v2')));
}
export async function cancelImport(id: string) {
  return known(parseImportJob(await request(`${base}/jobs/${uuid(id)}/cancel`, undefined, {}, undefined, 'v2')));
}
