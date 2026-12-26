import { describe, expect, it } from 'vitest';
import recorded from '../../api/fixtures/hypothesis/sessions.json';
import catalog from '../../api/fixtures/fx-study/catalog.json';
import { parseFxSeries } from '../../api/fxSeries';
import { hypothesisBody, parseCatalogue, type HypothesisBody, type Setup, type Timeframes } from '../../api/hypotheses';
import { entriesFor, fieldsFrom, hypothesisRequest, newFields, nextPair, parameterFields, parameterValue, shownFields, shownParameters, usesOf, type HypothesisFields } from './hypothesisForm';
import { followingUsual, movedText } from './hypothesisPresentation';

const plain = (text: string | null) => text?.replace(/\u00a0/g, ' ') ?? null;
const {setups, conditions} = parseCatalogue(recorded.catalogue);
const SESSION = 'session-sweep-reclaim-v1', FVG = 'fvg-retest-rejection-swing-v2', SWEEP = 'swing-sweep-reclaim-v2';
const R = 'risk-multiple-v1', NEAREST = 'nearest-swing-v1', SETUP_SWING = 'setup-swing-v1';
const find = (id: string, list = setups) => list.find(s => s.id === id)!, session = find(SESSION);
const source = parseFxSeries(catalog.data.series[0]), period = {start: 1_735_689_600_000_000n, end: 1_738_368_000_000_000n};
const on = (zone_tf_s: Timeframes['zone_tf_s'], observation_tf_s: Timeframes['observation_tf_s'] = 300) => ({zone_tf_s, observation_tf_s});
const form = (setup: string, plan: string | null, changes: Partial<HypothesisFields> = {}): HypothesisFields =>
  ({...newFields(setups), setup, plan, level: find(setup)?.level_hours ?? null, ...changes});
const send = (fields: HypothesisFields, list = setups) => hypothesisRequest(fields, find(fields.setup, list), source, period, undefined, conditions);
/** The choice of a setup or a plan, as the form makes it. */
const choose = (fields: HypothesisFields, setup: string, plan: string | null): HypothesisFields => ({...fields, setup, plan, planParameters: {}, ...nextPair(find(setup), plan, fields),
  ...(setup === fields.setup ? {} : {parameters: {}, level: find(setup).level_hours})});
const shownKeys = (setup: Setup, plan: string | null) => shownParameters(setup, plan).map(f => f.key);

describe('a field is there when the setup or the plan reads it', () => {
  it.each([[SESSION, R, false, false], [SESSION, NEAREST, false, true], [SESSION, SETUP_SWING, true, true], [SESSION, null, false, true],
    [FVG, R, true, false], [FVG, NEAREST, true, true], [SWEEP, R, true, true], [SWEEP, null, true, true]] as const)('%s with %s', (setup, plan, setup_timeframe, swing) => {
    expect(usesOf(find(setup), plan)).toEqual({setup_timeframe, swing});
    expect(shownKeys(find(setup), plan).includes('swing_left')).toBe(swing);
    expect(shownKeys(find(setup), plan).includes('swing_right')).toBe(swing);
    expect(shownKeys(find(setup), plan)).toContain('target_bars');
  });
  it('sends the entry timeframe and the usual Swing in the place of what is not there, also of a wrong number', () => {
    const typed = {parameters: {swing_left: '5', swing_right: 'x'}, ...on(14400)};
    expect(send(form(SESSION, R, typed))).toMatchObject({...on(300), parameters: {swing_left: 2, swing_right: 2}});
    expect(send(form(SESSION, NEAREST, {...typed, parameters: {swing_left: '5'}}))).toMatchObject({...on(300), parameters: {swing_left: 5, swing_right: 2}});
    expect(send(form(SESSION, NEAREST, typed))).toBeNull();
    expect(send(form(SESSION, SETUP_SWING, {...typed, parameters: {swing_left: '5'}}))).toMatchObject({...on(14400), parameters: {swing_left: 5}});
    expect(send(form(FVG, R, {...typed, parameters: {swing_left: '5'}}))).toMatchObject({...on(14400), parameters: {swing_left: 2}});
  });
  it('allows any layer above the entry', () => {
    const layers = [{timeframe_s: 900 as const, condition: 'trend', bars: null}];
    expect(send(form(SESSION, R, {...on(14400), layers}))!.context).toMatchObject([{timeframe_s: 900}]);
    expect(() => send(form(SESSION, SETUP_SWING, {...on(14400), layers}))).toThrow();
  });
  it('offers every entry while there is no setup timeframe', () => {
    expect(entriesFor(session, R, 300)).toEqual([60, 300, 900, 3600]);
    expect(entriesFor(session, SETUP_SWING, 300)).toEqual([60, 300]);
  });
  it('asks nobody for a name: a setup and a plan that only the catalogue knows', () => {
    const raw = structuredClone(recorded.catalogue) as any, at = (rows: any[], id: string) => rows.find(row => row.id === id);
    raw.data.plans.push(...[[false, false], [true, false], [false, true]].map(([setup_timeframe, swing], i) => ({...at(raw.data.plans, R), id: `test-${i}-v1`, uses: {setup_timeframe, swing}})));
    raw.data.setups.push({...at(raw.data.setups, SESSION), id: 'near-test-v1', plans: ['test-0-v1', 'test-1-v1', 'test-2-v1']});
    const list = parseCatalogue(raw).setups, near = find('near-test-v1', list);
    const seen = near.plans.map(({id}) => {
      const body = send(form('near-test-v1', id, {...on(3600), level: near.level_hours, parameters: {swing_left: '4'}}), list)!;
      return [body.zone_tf_s, body.parameters.swing_left, shownKeys(near, id).includes('swing_left')];
    });
    expect(seen).toEqual([[300, 2, false], [3600, 2, false], [300, 4, true]]);
  });
  it('shows everything for a catalogue that does not say, and refuses a wrong word', () => {
    const raw = structuredClone(recorded.catalogue) as any;
    for (const row of [...raw.data.setups, ...raw.data.plans]) delete row.uses;
    expect(usesOf(find(SESSION, parseCatalogue(raw).setups), R)).toEqual({setup_timeframe: true, swing: true});
    raw.data.setups[0].uses = {setup_timeframe: 'yes', swing: true};
    expect(() => parseCatalogue(raw)).toThrow('invalid_response');
  });
});

describe('switching the setup and its target', () => {
  it('there and back leaves the form and its request as they were', () => {
    const first = form(SESSION, SETUP_SWING, {...on(14400), parameters: {swing_left: '5', target_bars: '48'}});
    const away = choose(first, SESSION, R), back = choose(away, SESSION, SETUP_SWING);
    expect(shownFields(away, session)).toMatchObject({...on(300), parameters: {target_bars: '48'}});
    expect(back).toEqual(first);
    expect(send(back)).toEqual(send(first));
  });
  it('remembers a week through a setup that has none and does not ask for one', () => {
    const week = form(FVG, R, on(604800)), hours = choose(week, SESSION, R);
    expect(send(hours)).toMatchObject(on(300));
    expect(movedText(setups, week, hours)).toBe('');
    expect(choose(hours, FVG, R)).toMatchObject(on(604800));
    const asked = choose(hours, SESSION, SETUP_SWING);
    expect(asked).toMatchObject(on(28800));
    expect(plain(movedText(setups, hours, asked))).toContain('Таймфрейм сетапу зменшено до 8 год: більший для цього сетапу недоступний.');
  });
  it('raises a remembered setup timeframe that the entry has outgrown, and says so', () => {
    const hour = form(SESSION, R, on(300, 3600)), asked = choose(hour, SESSION, SETUP_SWING);
    expect(send(hour)).toMatchObject(on(3600, 3600));
    expect(asked).toMatchObject(on(3600, 3600));
    expect(movedText(setups, hour, asked)).toBe('Таймфрейм сетапу збільшено до 1 год: він не може бути меншим за таймфрейм входу.');
  });
});

describe('nothing changes silently', () => {
  const four = form(SESSION, SETUP_SWING, on(14400));
  it('the collapsed line has the usual value that follows the timeframes', () => {
    expect(plain(followingUsual(session, four))).toBe('чекати повернення 48 свічок по 5 хв (4 год)');
    expect(plain(followingUsual(session, form(SESSION, R, on(14400))))).toBe('чекати повернення 3 свічки по 5 хв (15 хв)');
    expect(followingUsual(session, {...four, parameters: {reclaim_bars: '5'}})).toBeNull();
    expect(plain(followingUsual(find(SWEEP), form(SWEEP, R, on(86400))))).toMatch(/^чекати зняття 20 свічок \(20 торгових днів\) · чекати повернення \d+ свічок по 5 хв \(.+\)$/);
  });
  it('a new usual value is announced with the old one, whatever has moved it', () => {
    const text = 'Типове «Чекати повернення» тепер 48 свічок по 5 хв (4 год), було 3 свічки по 5 хв (15 хв).';
    expect(plain(movedText(setups, {...four, ...on(300)}, four, 'zone_tf_s'))).toBe(text);
    expect(plain(movedText(setups, choose(four, SESSION, R), four))).toBe(text);
    expect(plain(movedText(setups, four, choose(four, SESSION, R)))).toBe('Типове «Чекати повернення» тепер 3 свічки по 5 хв (15 хв), було 48 свічок по 5 хв (4 год).');
    const typed = {...four, parameters: {reclaim_bars: '5'}};
    expect(movedText(setups, {...typed, ...on(300)}, typed, 'zone_tf_s')).toBe('');
    expect(plain(movedText(setups, form(SWEEP, R, on(3600)), form(SWEEP, R, on(86400)), 'zone_tf_s'))).toMatch(/^Типові значення тепер інші: чекати зняття — 20 .+, було .+; чекати повернення — .+, було .+\.$/);
  });
  it('a lowered entry keeps its words', () => {
    expect(movedText(setups, form(FVG, R, on(3600, 900)), form(FVG, R, on(300, 300)), 'zone_tf_s')).toContain('Таймфрейм входу зменшено до 5 хв: він не може бути більшим за таймфрейм сетапу.');
  });
  it('numbers of the user that do not go to another setup or plan are named', () => {
    const mine = form(SESSION, R, {parameters: {target_bars: '48', reclaim_bars: '3', swing_left: '7'}, planParameters: {multiple: '3'}, level: {city: 'tokyo', start: '09:00', end: '17:00'}});
    const multiple = session.known.find(p => p.id === R)!.parameters[0].label;
    expect(movedText(setups, mine, choose(mine, FVG, R))).toBe(`Змінені вами значення скинуто: «Чекати цілі», «Години рівня», «${multiple}».`);
    expect(movedText(setups, mine, choose(mine, SESSION, NEAREST))).toBe(`Змінені вами значення скинуто: «${multiple}».`);
  });
});

describe('an earlier run in the form', () => {
  const old = (changes: object = {}): HypothesisBody => hypothesisBody({...send(form(SESSION, SETUP_SWING, on(14400)))!, plan: {id: R, parameters: {multiple: 2}}, ...changes});
  const reclaim = parameterFields(session).find(f => f.key === 'reclaim_bars')!;
  it('keeps the number it waited for when its setup timeframe is not asked for any more', () => {
    const body = old();
    expect(body.zone_tf_s).toBe(14400);
    expect(body.parameters).not.toHaveProperty('reclaim_bars');
    const fields = fieldsFrom(body, setups);
    expect(parameterValue(shownFields(fields, session), reclaim)).toBe('48');
    expect(send(fields)).toMatchObject({...on(300), parameters: {...body.parameters, reclaim_bars: 48}});
    // The number stays through a visit to a target that asks for the timeframe.
    expect(send(choose(choose(fields, SESSION, SETUP_SWING), SESSION, R))!.parameters.reclaim_bars).toBe(48);
  });
  it.each([3, 7, 48])('keeps the number it was given: %i', bars => {
    const fields = fieldsFrom(old({parameters: {...old().parameters, reclaim_bars: bars}}), setups);
    expect(send(fields)!.parameters.reclaim_bars).toBe(bars);
  });
  it('comes back byte for byte where its timeframe is still read', () => {
    for (const [setup, plan] of [[FVG, R], [SWEEP, R], [SESSION, SETUP_SWING], [SWEEP, null]] as const) {
      const body = send(form(setup, plan, on(14400)))!;
      expect(JSON.stringify(send(fieldsFrom(body, setups)))).toBe(JSON.stringify(body));
    }
  });
});
