import { describe, expect, it } from 'vitest';
import recorded from '../../api/fixtures/hypothesis/sessions.json';
import ruled from '../../api/fixtures/hypothesis/conditions.json';
import traded from '../../api/fixtures/hypothesis/trades.json';
import catalog from '../../api/fixtures/fx-study/catalog.json';
import { parseFxSeries } from '../../api/fxSeries';
import { hypothesisBody, parseCatalogue, parseHypothesisDetail, type HypothesisBody, type Setup, type Timeframes } from '../../api/hypotheses';
import { entriesFor, fieldsFrom, hypothesisRequest, newFields, nextPair, parameterFields, parameterValue, sameRules, savedBody, shownFields, shownParameters, usesOf, type HypothesisFields } from './hypothesisForm';
import { changedText, followingUsual, latestText, movedText, timeframesLabel } from './hypothesisPresentation';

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
  it('names the setup timeframe of a run only when it is read', () => {
    const name = (setup: string, plan: string | null, zone: Timeframes['zone_tf_s'], entry: Timeframes['observation_tf_s'] = 300) => timeframesLabel(find(setup), plan === null ? null : {id: plan, parameters: {}}, on(zone, entry));
    expect([name(FVG, R, 3600), name(FVG, R, 3600, 3600), name(SESSION, SETUP_SWING, 14400)]).toEqual(['1 год → 5 хв', '1 год → 1 год', '4 год → 5 хв']);
    expect([name(SESSION, R, 3600), name(SESSION, null, 3600, 900)]).toEqual(['вхід 5 хв', 'вхід 15 хв']);
    // A plan that left the catalogue may have read it.
    expect(name(SESSION, 'gone-v1', 3600)).toBe('1 год → 5 хв');
  });
  it('gives two of the last runs different lines when any rule is different', () => {
    const {london} = recorded, {data} = london, layer = {timeframe_s: 14400 as const, condition: conditions[0].id, bars: conditions[0].bars.default[14400]!}, hours = {city: 'london' as const, start: '08:00', end: '17:00'};
    const usual = {...data.request.parameters, swing_left: 2, swing_right: 2};
    const run = {...data.request, symbol: 'EURUSD', setup: find(FVG), parameters: Object.fromEntries(find(FVG).parameters.map(p => [p.name, null])), level_hours: undefined, ...on(3600)} as any;
    const changes = [{}, {symbol: 'GBPUSD'}, {direction: 'short'}, on(14400), on(3600, 900), {years: [2023]}, {level_hours: data.request.level_hours}, {level_hours: {...data.request.level_hours, city: 'tokyo'}},
      {hours}, {hours: {...hours, end: '16:00'}}, {hours: {...hours, city: 'new_york'}}, {context: [layer]}, {context: [layer], context_required: true}, {context: [{...layer, timeframe_s: 86400, bars: conditions[0].bars.default[86400]!}]},
      {context: [{...layer, bars: layer.bars + 1}]}, {parameters: {...run.parameters, target_bars: 48}}];
    const lines = changes.map(change => latestText({...run, ...change}, conditions).join('\n'));
    expect(new Set(lines).size).toBe(changes.length);
    expect(lines[0]).toBe('EURUSD · Long · 1 год → 5 хв · 2023–2024');
    expect(lines[11]).toMatch(/\n\+ 4 год: /);
    expect(lines[12]).toMatch(/\nумова входу: 4 год: /);
    expect(lines.at(-1)).toMatch(/\nзмінено параметри$/);
    // What nothing reads is not a change; the Swing is read again with another target.
    const swing = {setup: find(SESSION), parameters: {...usual, swing_left: 5}, ...on(300)}, of = (id: string) => changedText({...run, ...swing, plan: {id, parameters: id === R ? {multiple: 2} : {}}}, conditions);
    expect([of(R), of(NEAREST)]).toEqual(['', 'Swing: свічок до 5']);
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
    expect(movedText(setups, mine, choose(mine, FVG, R))).toBe(`Змінені вами значення скинуто: «Чекати цілі», «Години, з яких беремо рівень», «${multiple}».`);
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
  it('leaves out again what the server had chosen itself', () => {
    const body = send(form(SWEEP, R, on(14400)))!, setup = find(SWEEP), reclaim = setup.parameters.find(p => p.name === 'reclaim_bars')!;
    expect(body.parameters).not.toHaveProperty(reclaim.name);
    const {setup: _, ...request} = body, saved = {setup, request: {...request, parameters: {...body.parameters, [reclaim.name]: null}}};
    expect(savedBody(saved as unknown as Parameters<typeof savedBody>[0])).toEqual(body);
  });
});

describe('«Змінити одне» sends the rules of the saved run', () => {
  const read = (catalogue: unknown, answer: unknown) => { const list = parseCatalogue(catalogue); return {list, run: parseHypothesisDetail(answer, list.setups)}; };
  /** Fields of the run, sent again over the same data without a touch. */
  const again = ({list, run}: ReturnType<typeof read>) => {
    const body = savedBody(run), data = {...source, series_family: body.series_family, series_id: body.series_id, revision_id: body.revision_id, manifest_sha256: body.manifest_sha256} as typeof source;
    return {body, sent: hypothesisRequest(fieldsFrom(body, list.setups), run.setup, data, {start: BigInt(body.start_us), end: BigInt(body.end_us)}, body.years, list.conditions)!};
  };
  it.each([
    ['hours and a required larger timeframe', read(traded.catalogue, ruled.ruled)], ['two larger timeframes to compare', read(traded.catalogue, traded.one)],
    ['many years', read(traded.catalogue, traded.years)],
  ] as const)('%s', (_, run) => {
    const {body, sent} = again(run);
    expect(sent).toEqual(body);
    expect(sameRules(sent, run.run)).toBe(true);
  });
  it('has something to repeat in every one of them', () => {
    expect(savedBody(read(traded.catalogue, ruled.ruled).run)).toMatchObject({hours: {city: 'london'}, context_required: true});
    expect(savedBody(read(traded.catalogue, traded.one).run).context).toHaveLength(2);
    expect(savedBody(read(traded.catalogue, traded.years).run).years).toEqual([2023, 2024]);
    expect(savedBody(read(recorded.catalogue, recorded.london).run).level_hours).toBeTruthy();
  });
  it('a setup timeframe that is not asked for any more: the number stays, and a second repeat changes nothing', () => {
    const {list, run} = read(recorded.catalogue, recorded.london), {body, sent} = again({list, run});
    expect(body).toMatchObject(on(3600));
    expect(body.parameters).not.toHaveProperty('reclaim_bars');
    expect(sent).toEqual({...body, zone_tf_s: 300, parameters: {...body.parameters, reclaim_bars: run.spec.parameters.reclaim_bars}});
    expect(hypothesisRequest(fieldsFrom(sent, list.setups), run.setup, {...source, series_family: body.series_family, series_id: body.series_id, revision_id: body.revision_id, manifest_sha256: body.manifest_sha256} as typeof source,
      {start: BigInt(body.start_us), end: BigInt(body.end_us)}, body.years, list.conditions)).toEqual(sent);
  });
  it('changed parameters and earlier rules', () => {
    const {list, run} = read(traded.catalogue, traded.one), setup = run.setup;
    const spec = {...run.spec, parameters: {...run.spec.parameters, target_bars: 48}}, changed = {...run, request: {...run.request, parameters: {...run.request.parameters, target_bars: 48}}, spec};
    const {body, sent} = again({list, run: changed});
    expect(sent).toEqual(body);
    expect(sent.parameters.target_bars).toBe(48);
    expect(sameRules(sent, changed)).toBe(true);
    const old = {...list, setups: list.setups.map(s => s.id === setup.id ? {...s, current: false} : s)}, was = {...run, setup: old.setups.find(s => s.id === setup.id)!};
    expect(again({list: old, run: was}).sent).toEqual(savedBody(run));
  });
});
