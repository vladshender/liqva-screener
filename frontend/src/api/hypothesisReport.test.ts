import { afterEach, describe, expect, it, vi } from 'vitest';
import { reportProblem } from '../features/research/HypothesisReport';
import { ApiError } from './client';
import recorded from './fixtures/hypothesis/report.json';
import { hypothesisReport, parseHypothesisReport } from './hypothesisReport';

// The answer was recorded from the real API on synthetic data.
const {report} = recorded, id = '00000001-0000-4000-8000-000000000000';
const changed = (data: object) => ({...report, data:{...report.data, ...data}});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('the report of a run', () => {
  it('is read as it was written', () => {
    expect(report.data.markdown.length).toBeGreaterThan(4096);
    expect(parseHypothesisReport(report)).toEqual({fileName:report.data.file_name, markdown:report.data.markdown});
  });
  it.each<[string, unknown]>([
    ['a path in the name', changed({file_name:'../liqva-EURUSD.md'})], ['another kind of file', changed({file_name:'liqva-EURUSD.exe'})],
    ['a name that is not Latin', changed({file_name:'liqva-Євро.md'})], ['no text', changed({markdown:null})], ['an empty text', changed({markdown:''})],
    ['a text past the limit', changed({markdown:'# ' + 'a'.repeat(200_000)})], ['one more field', changed({path:'x'})],
    ['a cut answer', {...report, meta:{...report.meta, truncated:true}}],
  ])('is not saved with %s', (_name, value) => {
    expect(() => parseHypothesisReport(value)).toThrow('invalid_response');
  });
  it('waits longer than other answers and only for a known kind of id', async () => {
    const fetch = vi.fn(async (_url: string, _init: RequestInit) => Response.json(report)), timeout = vi.spyOn(AbortSignal, 'timeout');
    vi.stubGlobal('fetch', fetch);
    await expect(hypothesisReport(id, new AbortController().signal)).resolves.toHaveProperty('fileName', report.data.file_name);
    expect(fetch.mock.calls[0]).toMatchObject([`/api/v2/research/hypotheses/history/${id}/report`, {method:'GET'}]);
    expect(timeout).toHaveBeenCalledExactlyOnceWith(180_000);
    await expect(hypothesisReport('../jobs', new AbortController().signal)).rejects.toThrow('invalid_response');
    expect(fetch).toHaveBeenCalledOnce();
  });
  it('says why there is none and offers to repeat', () => {
    const told = (code: string, status = 409) => reportProblem(new ApiError(code, status));
    expect(told('hypothesis_report_mismatch')).toEqual({title:'Звіт не збережено', tone:'error', code:'hypothesis_report_mismatch', actions:['reload'],
      text:'Числа журналу подій і підсумку цього запуску не сходяться, тому звіту немає.'});
    expect(told('study_unavailable').text).toBe('Файли цього запуску відсутні або пошкоджені, тому звіту немає.');
    expect(told('capacity_busy', 429).text).toBe('Сервер зайнятий. Повторіть запит пізніше.');
    expect(reportProblem(Error('invalid_response')).text).toBe('Відповідь сервера має неправильний формат.');
    expect(reportProblem(new DOMException('', 'TimeoutError')).text).toBe('Сервер не відповів вчасно. Повторіть запит.');
  });
});
