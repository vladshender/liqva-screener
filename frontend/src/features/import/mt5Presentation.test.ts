import { describe, expect, it } from 'vitest';
import { ApiError } from '../../api/client';
import type { ImportFile, ImportJob, ImportRow, Listing } from '../../api/fxImport';
import { fileDates, importProblem, jobPlace, jobSummary, loadedYearsText, newFiles, requestProblem, rowText, wasRefused } from './mt5Presentation';

const file = (id: string, changes = {}) => ({file_id: id, name: id, size: '1', reason: null, symbol: 'EURUSD', start: '2025-01-02T09:00', end: '2025-12-31T20:00',
  sha256: id, reserved: false, loaded: [] as string[], ...changes}) as ImportFile;
const receipt = {added_rows: 1234, overlap_rows: 0, closed_rows: 0, volume_rows: 0, source_rows: 1234, series_id: 's', revision_id: 'r', manifest_sha256: 'm'};
const row = (state: ImportRow['state'], changes = {}) => ({file_id: 'a', name: state, symbol: 'EURUSD', sha256: 'b', state,
  result: state === 'imported' ? receipt : null, error: null, ...changes}) as ImportRow;
const job = (state: ImportJob['state'], ...files: ImportRow[]) => ({job_id: 'j', state, server: 'Any', files}) as ImportJob;
const plain = (text: string) => text.replace(/\s/g, ' ');

describe('MT5 import texts', () => {
  it('offers files that are new for this server and never the reserved year', () => {
    const listing = {folder: 'ready', servers: ['A', 'B'], files: [file('new'), file('known', {loaded: ['A']}), file('late', {reserved: true}),
      {...file('odd'), reason: 'symbol', file_id: null}]} as unknown as Listing;
    expect(newFiles(listing, 'A').map(f => f.file_id)).toEqual(['new']);
    expect(newFiles(listing, 'B').map(f => f.file_id)).toEqual(['new', 'known']);
  });
  it('writes dates and years', () => {
    expect(fileDates(file('a'))).toBe('02.01.2025 – 31.12.2025');
    const year = (value: number, whole = true) => ({year: value, whole, reserved: false});
    const years = [year(2015), year(2016), year(2017), year(2019), year(2024, false)];
    expect([true, false].map(whole => loadedYearsText(years, whole))).toEqual(['2015–2017, 2019', '2024']);
    expect(loadedYearsText([year(2024, false)], true)).toBe('—');
  });
  it('tells what was stored, and holiday quotes only when there were some', () => {
    expect(plain(rowText(row('imported')))).toBe('Додано 1 234 бари · збіглися з наявними: 0');
    expect(plain(rowText(row('imported', {result: {...receipt, overlap_rows: 5, closed_rows: 7}})))).toBe(
      'Додано 1 234 бари · збіглися з наявними: 5 · пропущено святкових котирувань: 7');
    expect(rowText(row('unchanged'))).toBe('Уже завантажено, нічого не змінено');
  });
  it('explains every refusal in its own words and keeps codes out of them', () => {
    const problem = (code: string, line: number | null = null, time_us: string | null = null) => importProblem({code, row: line, time_us});
    const texts = [problem('fx_m1_conflict'), problem('fx_m1_quotes_in_closed_session', null, '1736589600000000'), problem('mt5_row_invalid', 57),
      problem('mt5_header_mismatch'), problem('mt5_file_changed'), problem('disk_free_floor'), problem('something_new')];
    expect(new Set(texts.map(t => t.title)).size).toBe(texts.length);
    expect(texts[1].title).toContain('11.01.2025');
    expect(texts[1].fix).toContain('не той сервер');
    expect(texts[2].title).toBe('Пошкоджено рядок 57');
    for (const {title, fix} of texts) expect(title + fix).not.toMatch(/fx_m1|mt5_|disk_|something/);
  });
  it('names the current file and sums the job up', () => {
    expect(jobPlace(job('running', row('imported'), row('failed'), row('importing'), row('waiting')))).toEqual({number: 3, total: 4, name: 'importing'});
    expect(jobPlace(job('running', row('imported'), row('waiting'))).number).toBe(2);
    expect(jobSummary(job('finished', row('imported'), row('unchanged'), row('failed')))).toBe('Готово: імпортовано 1 файл, уже було 1, відхилено 1');
    expect(jobSummary(job('cancelled', row('imported'), row('cancelled')))).toBe('Скасовано: імпортовано 1 файл, не розпочато 1');
  });
  it('knows which answers prove that nothing was started', () => {
    expect(wasRefused(new ApiError('job_busy', 409))).toBe(true);
    expect([new ApiError('internal_error', 500), new TypeError('network')].map(wasRefused)).toEqual([false, false]);
    expect(requestProblem(new ApiError('mt5_files_changed', 409))).toContain('Файли в папці змінилися');
  });
});
