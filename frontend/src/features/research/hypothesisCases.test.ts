import { describe, expect, it } from 'vitest';
import recorded from '../../api/fixtures/hypothesis/cases.json';
import sessions from '../../api/fixtures/hypothesis/sessions.json';
import { parseCatalogue, parseHypothesisDetail } from '../../api/hypotheses';
import { parseHypothesisCases, type CaseFilter, type CaseRow } from '../../api/hypothesisCases';
import * as text from './hypothesisCasesText';

const {setups} = parseCatalogue(sessions.catalogue), run = parseHypothesisDetail(recorded.detail, setups), {setup, request: {plan, direction}} = run;
const every: CaseFilter = {group: null, step: null, reason: null, year: null}, page = parseHypothesisCases(recorded.first, every), {counts} = page;
const [refused] = parseHypothesisCases(recorded.no_trade, {...every, group: 'no_trade', reason: 'spread', year: 2024}).rows;
const [merged] = parseHypothesisCases(recorded.no_entry, {group: 'no_entry', step: 'confirmed', reason: 'merged', year: 2024}).rows;
const [entered] = parseHypothesisCases(recorded.entered, {...every, group: 'entered', reason: 'expired', year: 2025}).rows;
const names = (row: CaseRow) => text.caseSteps(setup, plan, row, direction).map(step => step.name);

describe('the filter', () => {
  it('adds up in every direction', () => {
    const all = counts.reduce((sum, c) => sum + c.cases, 0);
    expect(page.groups.reduce((sum, group) => sum + text.groupCases(counts, group, null), 0)).toBe(all);
    for (const group of page.groups) for (const year of [null, 2024, 2025]) {
      const endings = text.endingOptions(counts, setup, plan, group, year).filter(option => text.optionOf(option.value).reason !== null);
      expect(endings.reduce((sum, option) => sum + option.cases, 0)).toBe(text.groupCases(counts, group, year));
      expect(text.yearOptions(counts, {...every, group}).reduce((sum, option) => sum + option.cases, 0)).toBe(text.groupCases(counts, group, null));
    }
  });
  it('names endings, reasons of the plan and steps of the setup in their usual order', () => {
    const labels = (group: 'trade' | 'no_trade' | 'no_entry') => text.endingOptions(counts, setup, plan, group, null).map(option => option.label);
    expect(labels('trade')).toEqual(['Ціль', 'Стоп']);
    expect(labels('no_trade')).toHaveLength(2);
    const steps = labels('no_entry').filter(label => label.endsWith(': усі')).map(label => label.slice(0, -5));
    expect(steps).toEqual(setup.steps.map(step => step.name).filter(name => steps.includes(name)));
    expect(labels('no_entry')).toContain('Повернення: об’єднано');
  });
  it('keeps a step and a reason in one value', () => {
    for (const option of [{step: null, reason: null}, {step: 'await_sweep', reason: null}, {step: 'await_sweep', reason: 'expired'}, {step: null, reason: 'stop'}])
      expect(text.optionOf(text.optionKey(option))).toEqual(option);
  });
});

describe('one case', () => {
  const [trade] = page.rows;
  it('a trade ends by its plan and tells both results', () => {
    expect(names(trade).slice(0, 3)).toEqual(['Рівень Swing', 'Рівень знято', 'Повернення']);
    expect(names(trade).slice(3)).toEqual(['Вхід', expect.stringMatching(/^Вихід: (ціль|стоп)$/)]);
    const facts = Object.fromEntries(text.caseFacts(trade, []));
    expect(Object.keys(facts).slice(0, 6)).toEqual(['До витрат', 'Після спреду', 'Спред на вході, піпси', 'Стоп, піпси', 'Ночей', 'Рівень']);
    expect(facts).toHaveProperty('Свічка рівня');
    expect(facts).not.toHaveProperty('Стоп і ціль в одній хвилині');
  });
  it('without a spread there is one result, and it says so', () => {
    const bare: CaseRow = {...trade, trade: {...trade.trade!, net: null, gross: {...trade.trade!.gross, doubtful: true}}, entry: {...trade.entry!, spread_pips: null}};
    const facts = text.caseFacts(bare, []).map(([name]) => name);
    expect(facts).toContain('До витрат, спреду у файлі немає');
    expect(facts).toContain('Стоп і ціль в одній хвилині');
    expect(facts.filter(name => name.includes('Спред') || name === 'Після спреду')).toEqual([]);
  });
  it('the price of a step says when it is the close of a candle, and an exit is the price of the trade', () => {
    const steps = text.caseSteps(setup, plan, trade, direction);
    expect(steps.map(step => step.caption)).toEqual([...trade.steps.map(step => step.close === null ? 'рівень' : 'закриття свічки'), null, null]);
    expect(steps.at(-1)!.price).toBe(text.priceText(trade.trade!.net!.price));
    expect(text.candleTime(steps[0])).toBe(text.serverTime(trade.steps[0].candle).slice(12));
    expect(text.candleTime({...steps[0], candle: {us: '0', server: '2024-12-15T23:55:00'}})).toBe('15.12.2024, 23:55');
    const beyond = {...trade, reason: 'stop', trade: {...trade.trade!, net: {...trade.trade!.net!, end: 'stop' as const, price: '9.0'}}};
    expect(text.caseSteps(setup, plan, beyond, direction).at(-1)!.note).toBe('Хвилина відкрилася вже за стопом');
  });
  it('a step without a close has the level or the zone of the case, whatever the setup is', () => {
    const steps = trade.steps.map((step, i) => ({...step, state: `any_${i}`, close: i ? step.close : null}));
    const first = (more: Partial<CaseRow>) => text.caseSteps(setup, plan, {...trade, steps, ...more}, direction)[0];
    expect(first({level: '1.27833', zone: null})).toMatchObject({price: '1,27833', caption: 'рівень'});
    expect(first({level: null, zone: {lower: '1.27', upper: '1.28'}})).toMatchObject({price: '1,27–1,28', caption: 'зона'});
    expect(first({level: null, zone: null})).toMatchObject({price: '—', caption: null});
  });
  it('is found on the chart by the last candle before its entry', () => {
    const candle = text.serverTime(trade.steps.at(-1)!.candle), place = `Відкрийте EURUSD, 5 хв, у MT5 цього самого сервера й перейдіть на ${candle}.`;
    expect(text.whereToFind(trade, run)).toBe(`${place} MT5 малює ціну продажу (Bid), а Short закривають за ціною купівлі (Ask), тому виходу на стопі на графіку може не бути видно.`);
    expect(text.whereToFind(trade, {...run, request: {...run.request, direction: 'long'}})).toBe(place);
    expect(text.whereToFind({...trade, trade: {...trade.trade!, net: null}}, run)).toBe(place);
    expect(text.whereToFind(merged, run)).toBeNull();
    // What the setup did after the entry is not where to look for it.
    const later = {...trade.steps[0], candle: {us: '9999999999999999', server: '2030-01-01T00:00:00'}, known: {us: '9999999999999999', server: '2030-01-01T00:00:00'}};
    expect(text.whereToFind({...trade, steps: [...trade.steps, later]}, run)).toContain(candle);
  });
  it('keeps UTC for the technical details', () => {
    const facts = text.utcFacts(text.caseSteps(setup, plan, trade, direction), trade);
    expect(facts).toContainEqual(['Вхід', text.utcTime(trade.entry!.at)]);
    expect(facts.at(-1)).toEqual(['Свічка рівня', text.utcTime(trade.pivot!)]);
  });
  it('an entry without a trade says why, a merged case names the other level', () => {
    expect(names(refused).at(-1)).toBe('Вхід без угоди');
    expect(names(merged).at(-1)).toBe('Об’єднано');
    expect(text.caseFacts(merged, [])).toContainEqual(['Цей вхід узяв інший рівень', text.originText(merged.merged_into!)]);
  });
  it('a winner that the run does not have is told in words, without a price', () => {
    const facts = Object.fromEntries(text.caseFacts({...merged, merged_into: {listed: false, level: null, zone: null}}, []));
    expect(facts['Цей вхід узяв інший рівень']).toBe(text.WINNER_UNKNOWN);
  });
  it('a run without a plan shows the steps of the setup, and a cut one is not a step', () => {
    expect(names(entered).at(-1)).toBe('Час вийшов');
    const cut = text.caseSteps(setup, undefined, {...entered, reason: 'censored', steps: entered.steps.slice(0, -1)}, direction);
    expect(cut.at(-1)).toMatchObject({name: 'Обірвано', at: null, price: '—', caption: null});
  });
  it('tells what the catalogue does not know by its id', () => {
    expect(text.stepName(setup, 'await_moon')).toBe('await_moon');
    expect(text.endingName(setup, plan, 'no_trade', 'too_wide')).toBe('too_wide');
  });
  it('shows the clock of the server as it was written, and prices with all digits', () => {
    expect(text.serverTime({us: '0', server: '2024-12-31T02:00:00'})).toBe('31.12.2024, 02:00');
    expect(text.serverTime({us: '0', server: '2024-12-31T02:00:05'})).toBe('31.12.2024, 02:00:05');
    expect(text.priceText('1.10340')).toBe('1,10340');
    expect(text.originText({level: null, zone: {lower: '1.1', upper: '1.2'}})).toBe('1,1–1,2');
  });
});
