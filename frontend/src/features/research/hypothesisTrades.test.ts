import { describe, expect, it } from 'vitest';
import sameNumbers from '../../api/fixtures/hypothesis/r.json';
import recorded from '../../api/fixtures/hypothesis/trades.json';
import { hypothesisBody, parseCatalogue, parseHypothesisDetail, type HypothesisBody } from '../../api/hypotheses';
import type { Trades } from '../../api/hypothesisTrades';
import { changedPlan, chosenPlanOf, fieldsFrom, newFields, offeredSetups, planProblem, sameRules } from './hypothesisForm';
import { formationName, ruleName, setupName, stepsOf, versionName } from './hypothesisPresentation';
import * as text from './hypothesisTradesText';

const {setups} = parseCatalogue(recorded.catalogue), [,, fvg, sweep] = setups;
const one = parseHypothesisDetail(recorded.one, setups), years = parseHypothesisDetail(recorded.years, setups);
const wire = Object.fromEntries(Object.entries(recorded.one.data.request).map(([k, v]) => [k, k === 'parameters' ? Object.fromEntries(Object.entries(v).filter(([, n]) => n !== null)) : v]));
const body = hypothesisBody(wire);

describe('the form with plans', () => {
  it('offers ready pairs of a formation and a plan', () => {
    const fields = newFields(setups);
    expect([fields.setup, fields.plan]).toEqual([fvg.id, 'nearest-swing-v1']);
    expect(offeredSetups(setups, fields).map(c => c.key)).toEqual([fvg, sweep].flatMap(s => s.plans.map(p => `${s.id}|${p.id}`)));
  });
  it('a request made without a plan is shown as it was sent', () => {
    const {plan: _, ...bare} = body, fields = fieldsFrom(hypothesisBody(bare), setups);
    expect(fields.plan).toBeNull();
    expect(offeredSetups(setups, fields).map(c => c.key)).toContain(sweep.id);
    expect(offeredSetups(setups, newFields(setups)).map(c => c.key)).not.toContain(sweep.id);
  });
  it('keeps the numbers of a plan and names the ones that are changed', () => {
    const fields = fieldsFrom(body, setups), [multiple] = sweep.plans[1].parameters;
    expect(fields).toMatchObject({setup: sweep.id, plan: 'risk-multiple-v1', planParameters: {multiple: '3'}});
    expect(chosenPlanOf(fields, sweep)).toEqual(body.plan);
    expect(chosenPlanOf({...fields, planParameters: {}}, sweep)).toEqual({id: 'risk-multiple-v1', parameters: {multiple: 2}});
    for (const wrong of ['', '0', '11', '2.5', '2R']) {
      expect(planProblem(multiple, wrong)).toBe('Введіть ціле число від 1 до 10.');
      expect(chosenPlanOf({...fields, planParameters: {multiple: wrong}}, sweep)).toBeNull();
    }
    // The name already says «3R»; another number would be told apart.
    expect(changedPlan(sweep, body.plan)).toBeNull();
    const silent = {...sweep, known: sweep.known.map(p => ({...p, short: 'ціль у ризиках'}))};
    expect(changedPlan(silent, body.plan)).toBe('Ціль у ризиках, R 3');
  });
  it('a final check repeats the plan', () => {
    const other: HypothesisBody[] = [{...body, plan: {id: 'risk-multiple-v1', parameters: {multiple: 2}}}, {...body, plan: undefined}];
    expect(sameRules(body, one)).toBe(true);
    for (const wrong of other) expect(sameRules(wrong, one)).toBe(false);
  });
});

describe('names', () => {
  it('put the formation and the plan together', () => {
    expect(ruleName(sweep, body.plan)).toBe('Зняття ліквідності · ціль 3R');
    expect(ruleName(fvg, {id: 'setup-swing-v1', parameters: {}})).toBe('FVG → повернення → відбиття · ціль — Swing таймфрейму сетапу');
    expect(ruleName(sweep, {id: 'gone-v1', parameters: {}})).toBe('Зняття ліквідності · gone-v1');
    expect(ruleName(fvg, null)).toBe(fvg.name);
    expect(versionName({...sweep, current: false}, body.plan)).toBe('Зняття ліквідності · ціль 3R · попередні правила');
    expect(setupName(setups, 'gone-v2', body.plan)).toBe('gone-v2 · risk-multiple-v1');
    expect(formationName(setups, fvg.id)).toBe('FVG → повернення → відбиття');
  });
  it('a setup with a plan ends at its entry', () => {
    expect(stepsOf(sweep, true).at(-1)?.state).toBe('confirmed');
    expect(stepsOf(sweep, false)).toHaveLength(sweep.steps.length);
  });
});

describe('results in R', () => {
  it('are rounded as in the report', () => {
    // The report is tested on the same file, so a number looks the same in both.
    expect(sameNumbers.map(([value]) => text.inR(value))).toEqual(sameNumbers.map(([, shown]) => shown));
    expect(['1234.500000000000', null].map(text.inR)).toEqual([`+1${String.fromCharCode(160)}234,50R`, '—']);
    expect(['2.1500', '0.5000', '12.0000', '-0.751000000000', null].map(text.inPips)).toEqual(['2,15', '0,5', '12', '−0,75', '—']);
  });
  const told = (mean: (string | null)[], chance: (string | null)[]) => {
    const trades = structuredClone(one.trades!), net = trades.net!;
    [net.mean_r, net.mean_ci_low_r, net.mean_ci_high_r] = mean;
    [net.against.difference_r, net.against.difference_ci_low_r, net.against.difference_ci_high_r] = chance;
    return (text.answers(trades) as text.Answer[]).map(a => a.answer);
  };
  const r = (n: number) => n.toFixed(12);
  it('answer two different questions', () => {
    expect(told([r(.2), r(.1), r(.3)], [r(.3), r(.1), r(.4)])).toEqual(['Так', 'Так']);
    // Better than by chance and still a loss.
    expect(told([r(-.1), r(-.2), r(-.05)], [r(.1), r(.01), r(.2)])).toEqual(['Ні', 'Так']);
    expect(told([r(.1), r(-.1), r(.3)], [r(-.1), r(-.2), r(-.01)])).toEqual(['Не видно', 'Ні, гірший']);
    expect(told([r(.1), r(0), r(.3)], [r(.1), r(0), r(.2)])).toEqual(['Не видно', 'Не видно']);
    expect(told([r(.1), null, null], [r(.1), null, null])).toEqual(['Ще не видно', 'Ще не видно']);
    expect((text.answers(one.trades!) as text.Answer[]).map(a => `${a.answer}: ${a.text}`)).toEqual([
      'Ні: у середньому −0,43R на угоду, 95% інтервал нижче нуля.', 'Не видно: різниця +0,00002R на угоду, але 95% інтервал містить нуль.']);
  });
  it('say why there is no answer', () => {
    const none = (changes: Partial<Trades>) => text.answers({...one.trades!, ...changes});
    expect(none({net: null, yearsWithoutSpread: [2021]})).toContain('немає спреду за роки: 2021');
    expect(none({trades: 0})).toBe('Угод немає, тому результату немає.');
    expect(none({net: {...one.trades!.net!, known: 0}})).toContain('не відоме');
    const alone = structuredClone(one.trades!);
    alone.net!.against.pairs = 0;
    expect((text.answers(alone) as text.Answer[])[1].answer).toBe('Невідомо');
  });
  it('tell the reserve, the years, the layers and the history', () => {
    expect(text.reserve(one.trades!)).toBe('Запасу на комісію немає: після спреду сетап уже не в плюсі.');
    expect(text.reserve({...one.trades!, net: {...one.trades!.net!, break_even_pips: '0.755000000000'}})).toContain('витримує ще 0,76 піпса');
    expect(text.tradesHeadline(one.summary.candidates, one.trades!)).toBe('З 131 випадку до входу дійшли 77, угод — 66');
    expect(text.tradeYearsText(years.years!.map(y => y.trades!))).toMatch(/^Після спреду в плюсі \d з 2 років, кращий за випадкові — у \d\.$/);
    expect(text.layerAnswer(one.tradesContext!.layers[0], one.trades!)).toContain('Замало днів для висновку: із виконаною умовою 3');
    expect(text.reasonText(sweep, body.plan!, 'spread')).toBe('Стоп не більший за спред');
    const row = {trades: 66, after_spread: true, mean_r: r(-.426), difference_r: r(.1), difference_ci_low_r: null, difference_ci_high_r: null};
    expect(text.tradesSummary(row)).toBe('Угод 66 · у середньому −0,43R після спреду · різниця з випадковими +0,10R (замало даних для інтервалу)');
    expect(text.tradesSummary({...row, after_spread: false, difference_r: null})).toContain('до витрат, спреду у файлі немає');
    expect(text.tradesSummary({...row, trades: 0})).toBe('Угод немає');
  });
});
