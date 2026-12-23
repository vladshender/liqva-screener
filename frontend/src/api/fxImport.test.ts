import { describe, expect, it } from 'vitest';
import { canImport, parseImportJob, parseListing } from './fxImport';

const meta = {request_id: '10000000-0000-4000-8000-000000000000', truncated: false};
const id = (digit: string) => digit.repeat(64);
const file = {file_id: id('a'), name: 'EURUSD_M1_202501020900_202512312000.csv', size: '22000000', reason: null, symbol: 'EURUSD',
  start: '2025-01-02T09:00', end: '2025-12-31T20:00', sha256: id('b'), reserved: false, loaded: ['Second-Server']};
const refused = {file_id: null, name: 'звіт.csv', size: '1', reason: 'name', symbol: null, start: null, end: null, sha256: null, reserved: false, loaded: []};
const listing = {folder: 'ready', servers: ['MetaQuotes-Demo', 'Second-Server'], files: [file, refused]};
const receipt = {added_rows: 10, overlap_rows: 2, closed_rows: 1, volume_rows: 0, source_rows: 13, series_id: 's2_' + id('c'),
  revision_id: meta.request_id, manifest_sha256: id('d')};
const row = {file_id: id('a'), name: file.name, symbol: 'EURUSD', sha256: id('b'), state: 'imported', result: receipt as unknown, error: null as unknown};
const problem = {code: 'mt5_row_invalid', row: 57, time_us: null};
const job = {job_id: meta.request_id, state: 'finished', server: 'MetaQuotes-Demo', files: [row]};
const list = (data: unknown) => parseListing({data, meta}), work = (data: unknown) => parseImportJob({data: {job: data}, meta});

describe('MT5 import answers', () => {
  it('keeps files that can be chosen apart from the refused ones', () => {
    expect(list(listing).files.map(canImport)).toEqual([true, false]);
    expect(list({folder: 'unconfigured', servers: ['Any server'], files: []}).folder).toBe('unconfigured');
  });
  it.each([
    {...listing, path: 'x'}, {...listing, folder: 'unavailable'}, {...listing, files: [file, file]},
    {...listing, files: [{...file, reason: 'size'}]}, {...listing, files: [{...file, sha256: null}]}, {...listing, files: [{...file, symbol: 'eurusd'}]},
    {...listing, files: [{...file, loaded: ['Unknown']}]}, {...listing, files: [{...refused, reason: null}]}, {...listing, files: [{...refused, reason: 'other'}]},
  ])('rejects a malformed list', value => { expect(() => list(value)).toThrow('invalid_response'); });
  it('reads a job in every state of its files', () => {
    expect(work(null)).toBeNull();
    const files = [row, {...row, state: 'unchanged', result: {...receipt, added_rows: null, overlap_rows: null, source_rows: null, revision_id: null, manifest_sha256: null}},
      {...row, state: 'failed', result: null, error: problem}, {...row, state: 'importing', result: null}, {...row, state: 'waiting', result: null}];
    expect(work({...job, state: 'running', files})!.files).toHaveLength(5);
  });
  it.each([
    {...job, files: []}, {...job, state: 'unknown'}, {...job, files: [{...row, result: null}]}, {...job, files: [{...row, error: problem}]},
    {...job, files: [{...row, result: {...receipt, added_rows: null}}]}, {...job, files: [{...row, result: {...receipt, added_rows: -1}}]},
    {...job, files: [{...row, state: 'waiting', result: null}]}, {...job, files: [{...row, state: 'failed', result: null}]},
    {...job, files: [{...row, state: 'failed', result: null, error: {...problem, code: 'C:\\path'}}]},
  ])('rejects a malformed job', value => { expect(() => work(value)).toThrow('invalid_response'); });
});
