import { describe, expect, it } from 'vitest';
import saved from '../../api/fixtures/hypothesis/topdown.json';
import catalog from '../../api/fixtures/fx-study/catalog.json';
import { parseFxSeries } from '../../api/fxSeries';
import { hypothesisBody, parseCatalogue, parseHypothesisDetail, type Division, type Layer } from '../../api/hypotheses';
import { emptyFields, fieldsFrom, hypothesisRequest, sameRules } from './hypothesisForm';
import { candlesText, droppedText, keptLayers, layerBars, layerHint, layerName, layerProblem, layerRule, layersText, layerVerdict, nextLayer, offeredLayers, requestLayers,
  type LayerField } from './hypothesisLayers';

const plain = (text: string) => text.replace(/\u00a0/g, ' ');
const {setups, conditions} = parseCatalogue(saved.catalogue), [zone] = conditions, setup = setups[2];
const two = parseHypothesisDetail(saved.two, setups);
const layer = (timeframe_s: LayerField['timeframe_s'], condition = 'fvg_zone', bars: string | null = null): LayerField => ({timeframe_s, condition, bars});

describe('names of layers', () => {
  it('follow the setup, from the largest', () => {
    expect(layersText(two.request.context, conditions)).toBe('+ день: рух у бік входу + 4 год: у зоні FVG');
    expect(layersText(undefined, conditions)).toBeNull();
    expect(layersText([], conditions)).toBeNull();
    expect(plain(layerRule(two.request.context![1], conditions))).toBe('Ціна в зоні FVG · Життя зони: 20 свічок');
  });
  it('are kept for a condition the catalogue no longer has', () => {
    expect(layerName({timeframe_s: 14400, condition: 'gone'}, conditions)).toBe('4 год: gone');
    expect(plain(layerRule({timeframe_s: 14400, condition: 'gone', bars: 3}, conditions))).toBe('gone · 3 свічки');
  });
});

describe('the form of layers', () => {
  it('offers only larger timeframes and none twice', () => {
    expect(offeredLayers(zone, 300, [])).toEqual([900, 3600, 14400, 28800, 86400, 604800, 2592000]);
    expect(offeredLayers(zone, 86400, [layer(604800)])).toEqual([2592000]);
    expect(offeredLayers(zone, 2592000, [])).toEqual([]);
    expect(nextLayer(conditions, 3600, [])).toEqual(layer(14400));
    expect(nextLayer(conditions, 3600, [layer(14400)])).toEqual(layer(28800));
    expect(nextLayer(conditions, 604800, [layer(2592000)])).toBeNull();
    expect(nextLayer(conditions, 300, [layer(900), layer(3600)])).toBeNull();
  });
  it('lets go of a layer that is not larger than the setup any more, and says so', () => {
    const {kept, dropped} = keptLayers([layer(14400), layer(86400)], 14400);
    expect([kept, dropped]).toEqual([[layer(86400)], [layer(14400)]]);
    expect(droppedText(dropped, 14400)).toBe('Прибрано 4 год: старший таймфрейм має бути більшим за таймфрейм сетапу, 4 год.');
    expect(droppedText([], 14400)).toBe('');
  });
  it('fills the usual number of candles and refuses a wrong one', () => {
    expect([900, 3600, 86400, 604800, 2592000].map(tf => layerBars(layer(tf as 900), conditions))).toEqual(['48', '24', '20', '12', '6']);
    expect(layerBars(layer(86400, 'trend'), conditions)).toBe('20');
    for (const [tf, bars, wrong] of [[86400, '500', false], [86400, '501', true], [604800, '105', true], [2592000, '24', false], [2592000, '25', true], [86400, '0', true],
      [86400, '', true], [86400, '1.5', true], [86400, ' 7 ', false]] as const) {
      expect(layerProblem(layer(tf, 'trend', bars), conditions) !== null, `${tf} ${bars}`).toBe(wrong);
    }
    expect(layerProblem(layer(86400, 'gone', '5'), conditions)).toContain('Цієї умови більше немає');
    expect(plain(layerHint(layer(86400, 'trend'), conditions))).toBe('На скільки придатних денних свічок раніше закрилася свічка, з якою порівнюємо');
    expect(plain(layerHint(layer(14400), conditions))).toBe('Скільки торгових свічок 4 год зона діє після появи');
  });
  it('sends the layers from the largest and nothing at all without them', () => {
    const source = parseFxSeries(catalog.data.series[0]), period = {start: 1735689600000000n, end: 1767218400000000n};
    const fields = {...emptyFields, setup: setup.id, layers: [layer(14400), layer(86400, 'trend', '5')]};
    const body = hypothesisRequest(fields, setup, source, period, undefined, conditions)!;
    const context: Layer[] = [{timeframe_s: 86400, condition: 'trend', bars: 5}, {timeframe_s: 14400, condition: 'fvg_zone', bars: 24}];
    expect(body.context).toEqual(context);
    expect(hypothesisBody(JSON.parse(JSON.stringify(body)))).toEqual(body);
    expect(requestLayers(fieldsFrom(body, setups).layers, conditions)).toEqual(context);
    const without = hypothesisRequest({...fields, layers: []}, setup, source, period, undefined, conditions)!;
    expect('context' in without).toBe(false);
    expect(hypothesisRequest({...fields, layers: [layer(14400, 'fvg_zone', 'x')]}, setup, source, period, undefined, conditions)).toBeNull();
  });
  it('a final check has the same layers as its run', () => {
    const {request, spec} = two, {parameters, ...rest} = request;
    const body = hypothesisBody({...rest, setup: setup.id, parameters: Object.fromEntries(Object.entries(parameters).filter(([, v]) => v !== null))});
    expect(sameRules(body, two)).toBe(true);
    expect(sameRules({...body, context: body.context!.slice(0, 1)}, {setup: two.setup, request, spec})).toBe(false);
    expect(sameRules({...body, context: [{...body.context![0], bars: 6}, body.context![1]]}, two)).toBe(false);
  });
});

describe('what a layer says', () => {
  const said = (low: string | null, high: string | null): string => {
    const value: Division = {...two.context!.layers[0], match_minus_other: {difference_pp: '1.000000000000', difference_ci_low_pp: low, difference_ci_high_pp: high,
      difference_ci_reason: low === null ? 'insufficient_days' : null}};
    return layerVerdict(value);
  };
  it('is decided on the exact interval', () => {
    expect(said('0.000000000001', '2.000000000000')).toMatch(/^Допомагає/);
    expect(said('-2.000000000000', '-0.000000000001')).toMatch(/^Заважає/);
    expect(said('0.000000000000', '2.000000000000')).toBe('Різниці не видно.');
    expect(said('-2.000000000000', '0.000000000000')).toBe('Різниці не видно.');
    expect(said(null, null)).toBe('Замало днів для висновку: із виконаною умовою 52, без неї 33, потрібно щонайменше по 30.');
  });
  it('names the candles that could not be used', () => {
    expect(plain(candlesText(two.context!.layers[0]))).toBe('Свічки день за цей час: придатних 130, непридатних 22, не завантажено 1.');
  });
});
