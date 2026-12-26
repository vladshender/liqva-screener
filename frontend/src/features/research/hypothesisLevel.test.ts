import { describe, expect, it } from 'vitest';
import recorded from '../../api/fixtures/hypothesis/sessions.json';
import catalog from '../../api/fixtures/fx-study/catalog.json';
import { parseFxSeries } from '../../api/fxSeries';
import { hypothesisBody, longLife, parseCatalogue, parseHypothesisDetail, parseHypothesisHistory, zonesOf, type HypothesisBody, type LevelHours } from '../../api/hypotheses';
import { parseVariants } from '../../api/hypothesisVariants';
import { hoursProblem, levelHint, levelProblem, rulesFacts, rulesText } from './hypothesisEntry';
import { fieldsFrom, hypothesisRequest, newFields, pairFor, sameRules, type HypothesisFields } from './hypothesisForm';
import { noLevels, stepsOf, windowsText } from './hypothesisPresentation';
import { changeText } from './hypothesisVariantsText';

const plain = (text: string | null) => text?.replace(/\u00a0/g, ' ') ?? null;
const {setups, conditions} = parseCatalogue(recorded.catalogue), SESSION = 'session-sweep-reclaim-v1', SWING = 'swing-sweep-reclaim-v2';
const session = setups.find(s => s.id === SESSION)!, swing = setups.find(s => s.id === SWING)!;
const read = (value: unknown) => parseHypothesisDetail(value, setups);
const [london, tokyo, unplanned, nothing] = [recorded.london, recorded.tokyo, recorded.plain, recorded.nothing].map(read);
const night: LevelHours = {city: 'london', start: '00:00', end: '08:00'}, asia: LevelHours = {city: 'tokyo', start: '09:00', end: '17:00'};
const copy = <T,>(value: T, change: (copy: any) => void): T => { const next = structuredClone(value); change(next); return next; };
const body = ({request: {parameters: _, ...rest}, setup}: typeof london): HypothesisBody => hypothesisBody({...rest, setup: setup.id, parameters: {}});

describe('a level from hours in the answers of the server', () => {
  it('is declared by the catalogue, with its usual hours', () => {
    expect(setups.filter(s => s.level_hours).map(s => s.id)).toEqual([SESSION]);
    expect(session.level_hours).toEqual(night);
    expect(session.parameters.map(p => p.name)).not.toContain('sweep_bars');
    expect(zonesOf(session.parameters[0]).at(-1)).toBe(28800);
    expect(longLife(session)).toBe(true);
    for (const wrong of [{...night, end: '00:00'}, {...night, city: 'paris'}, {...night, start: '24:00'}]) {
      expect(() => parseCatalogue(copy(recorded.catalogue, c => { c.data.setups.at(-1).level_hours = wrong; }))).toThrow('invalid_response');
    }
  });
  it('has its hours, its windows and the entry candles only', () => {
    expect([london.request.level_hours, tokyo.request.level_hours]).toEqual([night, asia]);
    expect(london.summary.windows).toEqual({total: 519, levels: 516, without: {closed: 0, gap: 3, not_loaded: 0, no_quotes: 0}});
    expect(london.years!.map(row => row.summary.windows!.total).reduce((a, b) => a + b)).toBe(519);
    expect(london.years!.every(row => row.grids.map(g => g.timeframe_s).join() === '300')).toBe(true);
    expect(unplanned.comparison!.entries).toBeGreaterThan(0);
    expect(nothing.summary.windows).toMatchObject({total: 1, levels: 0});
  });
  it('is refused when the hours and the numbers disagree', () => {
    const wrong = (change: (data: any) => void) => () => read(copy(recorded.london, value => change(value.data)));
    expect(wrong(() => {})).not.toThrow();
    for (const change of [(d: any) => { delete d.request.level_hours; }, (d: any) => { d.request.level_hours.end = '07:00'; }, (d: any) => { d.request.level_hours.city = 'tokyo'; },
      (d: any) => { delete d.spec.level_hours; }, (d: any) => { delete d.summary.level_windows; }, (d: any) => { d.summary.level_windows.total++; },
      (d: any) => { d.summary.level_windows.total++; d.summary.level_windows.without.closed++; }, (d: any) => { d.summary.level_windows.levels--; d.summary.level_windows.without.gap++; },
      (d: any) => { const {without} = d.years[0].summary.level_windows; without.gap--; without.closed++; }]) expect(wrong(change), String(change)).toThrow('invalid_response');
    // Another setup has neither hours nor windows.
    expect(() => parseHypothesisHistory(copy(recorded.history, value => { value.data.runs.find((run: any) => run.setup === SWING).level_hours = night; }), setups, null)).toThrow('invalid_response');
    expect(() => parseHypothesisHistory(copy(recorded.history, value => { delete value.data.runs.find((run: any) => run.setup === SESSION).level_hours; }), setups, null)).toThrow('invalid_response');
  });
});

describe('the form of a level from hours', () => {
  const found = parseFxSeries(catalog.data.series[0]);
  const fields = (changes: Partial<HypothesisFields> = {}): HypothesisFields => ({...newFields(setups), setup: SESSION, plan: 'risk-multiple-v1', level: night, zone_tf_s: 3600, ...changes});
  const request = (changes: Partial<HypothesisFields> = {}, setup = session) =>
    hypothesisRequest(fields(changes), setup, found, {start: 1_735_689_600_000_000n, end: 1_738_368_000_000_000n}, undefined, conditions);

  it('sends them apart from the hours of an entry', () => {
    const sent = request({hours: {city: 'new_york', start: '08:00', end: '12:00'}})!;
    expect(sent).toMatchObject({setup: SESSION, level_hours: night, hours: {city: 'new_york', start: '08:00', end: '12:00'}});
    expect(sent.parameters).not.toHaveProperty('sweep_bars');
    expect(fieldsFrom(sent, setups)).toMatchObject({level: night, hours: {city: 'new_york'}});
    expect(request({setup: SWING, level: null}, swing)).not.toHaveProperty('level_hours');
    expect(() => hypothesisBody({...sent, level_hours: {...night, end: '00:00'}})).toThrow();
    expect(() => hypothesisBody({...sent, hours: asia})).toThrow();
  });
  it('names the wrong time, and has no request with it', () => {
    const at = (start: string, end: string, entry = 300) => levelProblem({city: 'london', start, end}, entry);
    expect(at('00:00', '08:00')).toBeNull();
    expect(at('22:00', '06:00')).toBeNull();
    expect(at('08:30', '12:00', 900)).toBeNull();
    expect(at('8:00', '12:00')).toEqual({field: 'start', text: 'Введіть час від 00:00 до 23:59, наприклад 08:00.'});
    expect(at('08:00', '08:00')).toEqual({field: 'end', text: 'Початок і кінець мають відрізнятися.'});
    expect(at('00:07', '08:00')).toEqual({field: 'start', text: 'Час має ділитися на свічку входу, 5 хв, наприклад 08:05.'});
    expect(at('00:00', '08:30', 3600)).toEqual({field: 'end', text: 'Для входу 1 год вкажіть цілу годину, наприклад 08:00.'});
    expect(request({level: {...night, end: '08:02'}})).toBeNull();
    expect(hoursProblem({city: 'london', start: '08:00', end: '08:02'}, 300)?.field).toBe('end');
  });
  it('says which price it is, whose clock it is and whether that clock is changed', () => {
    expect(levelHint(night, 'long')).toBe('Рівень — низ цих годин. Це місцевий час Лондона: літній час ураховується сам.');
    expect(levelHint({...asia, start: '22:00', end: '06:00'}, 'short')).toBe('Рівень — верх цих годин. Це місцевий час Токіо: там годинник не переводять. Години закінчуються наступного дня.');
  });
  it('has no days, weeks and months', () => {
    expect(pairFor(session, {zone_tf_s: 604800, observation_tf_s: 300})).toEqual({zone_tf_s: 28800, observation_tf_s: 300});
  });
});

describe('the words about a level from hours', () => {
  it('keep it apart from the hours of an entry', () => {
    const both = {...london.request, hours: {city: 'london' as const, start: '08:00', end: '17:00'}};
    expect(rulesText(both, conditions)).toBe('Години рівня: 00:00–08:00, час Лондона · Години входу: 08:00–17:00, час Лондона');
    expect(rulesFacts(both, conditions)).toEqual([['Години рівня', '00:00–08:00, час Лондона; рівень — низ цих годин'], ['Години входу', '08:00–17:00, час Лондона']]);
    expect(rulesFacts({...tokyo.request, direction: 'short'}, conditions)[0][1]).toContain('рівень — верх цих годин');
  });
  it('tell every window and why some have no level', () => {
    expect(plain(windowsText(london.summary.windows!))).toBe('Вікон 519 — рівнів 516 — без рівня 3: пропуск котирувань понад 5 хв — 3');
    expect(windowsText({total: 9, levels: 0, without: {closed: 4, gap: 2, not_loaded: 2, no_quotes: 1}}))
      .toBe('Вікон 9 — рівнів 0 — без рівня 9: частину годин ринок закритий — 4, пропуск котирувань понад 5 хв — 2, дані не завантажено — 2, не було котирувань — 1');
    const none = {closed: 0, gap: 0, not_loaded: 0, no_quotes: 0};
    expect(windowsText({total: 2, levels: 2, without: none})).toBe('Вікон 2 — рівнів 2 — без рівня 0');
    expect(noLevels(london.summary.windows!)).toBeNull();
    expect(noLevels(nothing.summary.windows!)).toBe('Жодні з цих годин не дали рівня, тому нових випадків немає.');
    expect(noLevels({total: 0, levels: 0, without: none})).toBe('За цей час задані години жодного разу не закінчилися, поки ринок був відкритий.');
    expect(stepsOf(session, true).map(step => step.name)).toEqual(['Рівень сесії', 'Рівень знято', 'Повернення']);
  });
  it('name other hours in a comparison, also against a Swing', () => {
    const lines = (value: unknown, was: string, became: string) => {
      const {comparison} = parseVariants(value, setups, [was, became]);
      return comparison!.changes.map(change => changeText(change, setups, comparison!.was, comparison!.became, conditions));
    };
    const ids = (value: {data: {comparison: Record<'was' | 'became', {id: string}>}}) => [value.data.comparison.was.id, value.data.comparison.became.id] as const;
    expect(lines(recorded.hours, ...ids(recorded.hours))).toEqual([['Години рівня', '00:00–08:00, час Лондона', '09:00–17:00, час Токіо']]);
    expect(lines(recorded.swing, ...ids(recorded.swing))).toEqual([['Сетап', 'Зняття ліквідності', 'Зняття рівня сесії'], ['Години рівня', 'немає', '09:00–17:00, час Токіо']]);
  });
  it('a final check with other hours is not the same rules', () => {
    expect(sameRules(body(london), london)).toBe(true);
    expect(sameRules({...body(london), level_hours: asia}, london)).toBe(false);
  });
});
