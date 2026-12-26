import { describe, expect, it } from 'vitest';
import attempts from '../../api/fixtures/hypothesis/attempts.json';
import sessions from '../../api/fixtures/hypothesis/sessions.json';
import recorded from '../../api/fixtures/hypothesis/trades.json';
import { parseCatalogue, parseHypothesisDetail } from '../../api/hypotheses';
import { dividedText, pathShort, runLine, warnings } from './hypothesisResultText';

const {setups} = parseCatalogue(recorded.catalogue), one = parseHypothesisDetail(recorded.one, setups), years = parseHypothesisDetail(recorded.years, setups);
const level = parseHypothesisDetail(sessions.london, parseCatalogue(sessions.catalogue).setups);

describe('the first screen of a result', () => {
  it('names the run, and the setup timeframe only when something reads it', () => {
    expect(runLine(one)).toBe('EURUSD · Short · сетап 1 год, вхід 5 хв · 01.04–31.05.2024 · 66 угод');
    expect(runLine(level)).toMatch(/^EURUSD · Long · вхід 5 хв · роки 2023–2024 · \d+ уг/);
  });
  it('says what changes the meaning of the numbers, and nothing without it', () => {
    const quiet = {...one, historyFrom: null, years: null, summary: {...one.summary, long: null}, trades: structuredClone(one.trades!)};
    quiet.trades.net!.ends.unknown = 0;
    expect(warnings(quiet)).toEqual([]);
    const unknown = structuredClone(quiet);
    Object.assign(unknown.trades.net!, {unknown_as_loss_r: '-0.051000000000'}).ends.unknown = 3;
    expect(warnings(unknown)).toEqual(['Угод із невідомим кінцем: 3. У середнє їх не враховано; якби кожна була −1R, середнє було б −0,05R.']);
    expect(warnings({...quiet, historyFrom: quiet.request.start_us})).toEqual(['Даних до початку періоду немає. Випадки, що почалися раніше, сюди не ввійшли.']);
    const long = (cases: number) => ({carried_in: 0, long_gaps: {cases, entries: 0}}), rows = years.years!;
    expect(warnings({...quiet, summary: {...quiet.summary, long: long(4)}, years: rows.map((row, i) =>
      ({...row, historyFrom: i ? null : quiet.request.start_us, summary: {...row.summary, long: long(i ? 4 : 0)}}))})).toEqual([
      `Даних до початку періоду бракує (рік ${rows[0].year}): випадки, що почалися раніше, сюди не ввійшли.`, `Випадків із пропуском котирувань понад 5 хв: 4 із 131 (рік ${rows[1].year}).`]);
  });
  it('counts the variants of a run that divides its entries as the server does', () => {
    expect(dividedText(1)).toContain('за два варіанти');
    expect(dividedText(2)).toContain('за чотири варіанти');
    expect([1, 2].map(dividedText).map((text, i) => text.endsWith(attempts.added[i]))).toEqual([true, true]);
    expect(pathShort(772, {...one.trades!, trades: 462})).toBe('772 випадки → 462 угоди');
  });
});
