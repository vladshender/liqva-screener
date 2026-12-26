import { describe, expect, it } from 'vitest';
import ruled from '../../api/fixtures/hypothesis/conditions.json';
import sessions from '../../api/fixtures/hypothesis/sessions.json';
import traded from '../../api/fixtures/hypothesis/trades.json';
import catalog from '../../api/fixtures/fx-study/catalog.json';
import { parseFxSeries } from '../../api/fxSeries';
import { hypothesisBody, parseCatalogue, type HypothesisBody } from '../../api/hypotheses';
import { fieldsFrom, hypothesisRequest, newFields, nextPair, offeredPlans, offeredSetups, partialYears, resolvedParameters, targetPlace, targetText, usesOf, withPlan, withSetup, type HypothesisFields } from './hypothesisForm';
import { formationName, movedText, PARTIAL, partialShort, spreadText, triedBefore } from './hypothesisPresentation';

const {setups, conditions} = parseCatalogue(sessions.catalogue);
const SESSION = 'session-sweep-reclaim-v1', FVG = 'fvg-retest-rejection-swing-v2', SWEEP = 'swing-sweep-reclaim-v2', OLD = 'fvg-retest-rejection-swing-v1';
const R = 'risk-multiple-v1', NEAREST = 'nearest-swing-v1', SETUP_SWING = 'setup-swing-v1';
const find = (id: string) => setups.find(s => s.id === id)!;
const source = parseFxSeries(catalog.data.series[0]), period = {start: 1_735_689_600_000_000n, end: 1_738_368_000_000_000n};
const send = (fields: HypothesisFields) => hypothesisRequest(fields, find(fields.setup), source, period, undefined, conditions);

/** What the one list of pairs did before there were two: a line of it was a setup with a target. */
const paired = (fields: HypothesisFields, id: string, plan: string | null): HypothesisFields => ({...fields, setup: id, plan, planParameters: {}, ...nextPair(find(id), plan, fields),
  ...(id === fields.setup ? {} : {parameters: {}, level: find(id).level_hours})});
/** The same choice in the two lists: the setup, then its target when it is another one. */
const listed = (fields: HypothesisFields, id: string, plan: string | null): HypothesisFields => {
  const chosen = id === fields.setup ? fields : {...fields, ...withSetup(setups, fields, id)};
  return chosen.plan === plan ? chosen : {...chosen, ...withPlan(find(id), chosen, plan)};
};

describe('the request of the two lists is the request of the one', () => {
  const starts: [string, Partial<HypothesisFields>][] = [['the first form', {}], ['Short on other timeframes', {direction: 'short', zone_tf_s: 14400, observation_tf_s: 900}],
    ['a month', {zone_tf_s: 2592000, observation_tf_s: 300}], ['entries of an hour', {zone_tf_s: 28800, observation_tf_s: 3600}],
    ['hours of entry and typed numbers', {hours: {city: 'london', start: '08:00', end: '17:00'}, parameters: {target_bars: '48'}}]];
  it.each(starts)('for every pair, from %s', (_, changes) => {
    const from = {...newFields(setups), ...changes}, pairs = offeredSetups(setups, from);
    expect(pairs).toHaveLength(9);
    for (const {setup, plan} of pairs) {
      const sent = send(listed(from, setup.id, plan));
      expect(sent).not.toBeNull();
      expect(sent).toEqual(send(paired(from, setup.id, plan)));
    }
  });
  it('the lists together hold the same pairs', () => {
    const from = newFields(setups), both = setups.filter(s => s.current).flatMap(s => offeredPlans(setups, {...from, ...withSetup(setups, from, s.id)}).map(plan => [s.id, plan]));
    expect(both).toEqual(offeredSetups(setups, from).map(({setup, plan}) => [setup.id, plan]));
  });
  const requests = [ruled.ruled, ruled.none, sessions.london, sessions.tokyo, sessions.plain, sessions.nothing, traded.old, traded.one, traded.years].map(({data}) => data.request as Record<string, unknown>);
  it('a repeated run is sent as it was', () => {
    for (const {parameters, ...rest} of requests) {
      const body: HypothesisBody = hypothesisBody({...rest, parameters: Object.fromEntries(Object.entries(parameters as object).filter(([, value]) => value !== null))});
      const fields = fieldsFrom(body, setups), sent = hypothesisRequest(fields, find(fields.setup), {...source, ...body} as unknown as typeof source, {start: BigInt(body.start_us), end: BigInt(body.end_us)}, body.years, conditions);
      const setup = find(fields.setup);
      // As before: a setup timeframe that nothing reads is the entry one, and the number it gave is then named.
      if (usesOf(setup, fields.plan).setup_timeframe) expect(sent).toEqual(body);
      else expect({...sent, parameters: resolvedParameters(setup, sent!)}).toEqual({...body, zone_tf_s: body.observation_tf_s, parameters: resolvedParameters(setup, body)});
      expect(offeredPlans(setups, fields)).toContain(fields.plan);
    }
  });
});

describe('another setup', () => {
  const mine = {...newFields(setups), ...withPlan(find(FVG), newFields(setups), R), planParameters: {multiple: '3'}};
  it('keeps the target with its number', () => {
    const next = {...mine, ...withSetup(setups, mine, SESSION)};
    expect(next).toMatchObject({setup: SESSION, plan: R, planParameters: {multiple: '3'}, parameters: {}, level: find(SESSION).level_hours});
    expect(send(next)!.plan).toEqual({id: R, parameters: {multiple: 3}});
    // What is kept is not announced as lost.
    expect(movedText(setups, mine, next)).not.toContain('скинуто');
  });
  it('starts with its first target when it has no such one', () => {
    const fewer = setups.map(s => s.id === SWEEP ? {...s, plans: s.plans.filter(p => p.id !== R)} : s);
    expect(withSetup(fewer, mine, SWEEP)).toMatchObject({plan: NEAREST, planParameters: {}});
    expect(movedText(fewer, mine, {...mine, ...withSetup(fewer, mine, SWEEP)})).toContain('скинуто: «Ціль у ризиках, R»');
  });
  it('another target takes the numbers of the last one away, and nothing of the setup', () => {
    const typed = {...mine, parameters: {target_bars: '48'}};
    expect({...typed, ...withPlan(find(FVG), typed, SETUP_SWING)}).toMatchObject({plan: SETUP_SWING, planParameters: {}, parameters: {target_bars: '48'}});
  });
  it('an earlier version is in the list only while its run is repeated, and says so', () => {
    const {setup: _, plan: __, level_hours: ___, ...first} = send(mine)!, old = fieldsFrom(first as HypothesisBody, setups);
    expect([old.setup, old.plan]).toEqual([OLD, null]);
    expect(offeredPlans(setups, old)).toEqual([null]);
    expect(formationName(setups, OLD)).toMatch(/ · попередні правила$/);
    const next = {...old, ...withSetup(setups, old, FVG)};
    expect(next.plan).toBe(NEAREST);
    expect(offeredSetups(setups, next).map(c => c.setup.id)).not.toContain(OLD);
  });
  it('a run without a plan is one line of the targets, and only while it is chosen', () => {
    const bare = {...mine, plan: null};
    expect(offeredPlans(setups, bare)).toEqual([NEAREST, R, SETUP_SWING, null]);
    expect(targetText(find(FVG), null, null)).toBe('Без плану · результат не в R');
    expect(offeredPlans(setups, {...bare, ...withPlan(find(FVG), bare, R)})).not.toContain(null);
  });
});

describe('the words of the form', () => {
  it('a target is named by the catalogue, with the numbers of the form', () => {
    const setup = find(SWEEP);
    expect(setup.plans.map(p => targetText(setup, p.id, null))).toEqual(['Найближчий Swing', '2R · відстань до стопа × 2', 'Swing таймфрейму сетапу']);
    expect(targetText(setup, R, {id: R, parameters: {multiple: 3}})).toBe('3R · відстань до стопа × 3');
    expect(targetText(setup, 'gone-v1', null)).toBe('gone-v1');
  });
  it('the place of a target is told by the side and the number, and only when it is known', () => {
    const {plans} = find(SWEEP), place = (id: string, side: 'long' | 'short', parameters = {}) => targetPlace(plans.find(p => p.id === id)!, side, {id, parameters});
    expect(place(NEAREST, 'long')).toBe('найближча недавня вершина, якої ціна ще не пробила.');
    expect(place(NEAREST, 'short')).toBe('найближче недавнє дно, якого ціна ще не пробила.');
    expect(place(SETUP_SWING, 'long')).toBe('найближча вершина на свічках сетапу, якої ціна ще не пробила.');
    expect([1, 2, 5, 10].map(multiple => place(R, 'short', {multiple}))).toEqual(['на такій самій відстані від входу, як стоп.', 'удвічі далі від входу, ніж стоп.',
      "уп'ятеро далі від входу, ніж стоп.", 'удесятеро далі від входу, ніж стоп.']);
    const plan = plans.find(p => p.id === R)!;
    expect(targetPlace(plan, 'long', null)).toBeNull();
    expect(targetPlace({...plan, target_long: null}, 'long', {id: R, parameters: {multiple: 2}})).toBeNull();
    expect(targetPlace({...plan, target_long: 'множник {multiple}', parameters: [{...plan.parameters[0], words: []}]}, 'long', {id: R, parameters: {multiple: 2}})).toBe('множник 2');
  });
  it('the years that are not whole are named, and only the chosen ones', () => {
    const years = [2015, 2023, 2024].map(year => ({year, whole: year === 2024, reserved: false}));
    const used = {series: source, years};
    expect(partialYears(used, [2023, 2024])).toEqual([2023]);
    expect(partialYears(used, [2024])).toEqual([]);
    expect(partialShort([2023])).toBe('2023 рік неповний, запускати можна');
    expect(partialShort([2015, 2023])).toBe('2015, 2023 роки неповні, запускати можна');
    expect(PARTIAL).toBe('Запуск сам перевірить свічки. Якщо повних менше 90%, він зупиниться ще до розрахунку.');
  });
  it('the spread is promised only when the file has it', () => {
    expect([true, false].map(spreadText)).toEqual(['спред ураховано, якщо він є у файлі', 'спред не враховано']);
  });
  it('the number of tried variants', () => {
    expect([0, 1, 2, 5].map(triedBefore)).toEqual(['Цей сетап ще не перевіряли.', ...['1 варіант', '2 варіанти', '5 варіантів'].map(n =>
      `Уже перевірено ${n} цього сетапу. Кожен новий варіант збільшує шанс випадкової удачі.`)]);
  });
});
