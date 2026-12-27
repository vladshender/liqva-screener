import { describe, expect, it } from 'vitest';
import attempts from '../../api/fixtures/hypothesis/attempts.json';
import sameAnswers from '../../api/fixtures/hypothesis/answers.json';
import sameNumbers from '../../api/fixtures/hypothesis/r.json';
import recorded from '../../api/fixtures/hypothesis/trades.json';
import { hypothesisBody, parseCatalogue, parseHypothesisDetail, type HypothesisBody } from '../../api/hypotheses';
import { parseTradesOverview, type Trades } from '../../api/hypothesisTrades';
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

describe('a row of the history', () => {
  const [row] = recorded.history.data.runs.filter(run => run.trades), saved = row.trades!;
  it('has the range of its result', () => {
    const range = ({mean_ci_low_r, mean_ci_high_r}: {mean_ci_low_r: string | null; mean_ci_high_r: string | null}) => [mean_ci_low_r, mean_ci_high_r];
    const net = [recorded.one, recorded.years].map(({data}) => data.trades.net).find(side => side.mean_r === saved.mean_r)!;
    expect(range(net)).not.toContain(null);
    expect(range(parseTradesOverview(saved))).toEqual(range(net));
  });
  it('is refused with half a range, a turned one or one without its mean', () => {
    const {mean_ci_low_r: low, mean_ci_high_r: high} = saved;
    for (const wrong of [{mean_ci_low_r: null}, {mean_ci_high_r: null}, {mean_ci_low_r: high, mean_ci_high_r: low}, {mean_r: null}, {after_spread: false, difference_r: null, difference_ci_low_r: null, difference_ci_high_r: null}])
      expect(() => parseTradesOverview({...saved, ...wrong})).toThrow();
    const {mean_ci_low_r: _, ...without} = saved;
    expect(() => parseTradesOverview(without)).toThrow();
  });
  it('has the reserve of a new run, and only next to a range', () => {
    const zero = '0.000000000000', bare = {after_spread: false, mean_ci_low_r: null, mean_ci_high_r: null, difference_r: null, difference_ci_low_r: null, difference_ci_high_r: null};
    expect(parseTradesOverview(saved).reserve).toBeNull();
    expect(parseTradesOverview({...saved, reserve_ci_low_r: zero}).reserve).toEqual({mean_ci_low_r: zero});
    expect(parseTradesOverview({...saved, mean_ci_low_r: null, mean_ci_high_r: null, reserve_ci_low_r: null}).reserve).toEqual({mean_ci_low_r: null});
    for (const wrong of [{reserve_ci_low_r: null}, {mean_ci_low_r: null, mean_ci_high_r: null, reserve_ci_low_r: zero}, {...bare, reserve_ci_low_r: null}])
      expect(() => parseTradesOverview({...saved, ...wrong})).toThrow();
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
  /** The mean with its interval, then the difference from random entries with its own. */
  const told = (mean: (string | null)[], chance: (string | null)[], changes: Partial<Trades> = {}) => {
    const trades = {...structuredClone(one.trades!), ...changes}, net = trades.net!;
    [net.mean_ci_low_r, net.mean_r, net.mean_ci_high_r] = mean;
    [net.against.difference_ci_low_r, net.against.difference_r, net.against.difference_ci_high_r] = chance;
    net.units = 12; net.against.units = 11;
    return text.answers(trades) as text.Answer[];
  };
  const r = (n: number) => n.toFixed(12), any = [r(-.1), r(.1), r(.3)], none = [null, r(.1), null];
  const own = (low: number, mean: number, high: number) => { const [{answer, text, tone}] = told([low, mean, high].map(r), any); return [answer, text, tone]; };
  const chance = (low: number, mean: number, high: number) => { const [, {answer, text, tone}] = told([.1, .2, .3].map(r), [low, mean, high].map(r)); return [answer, text, tone]; };
  // The report is tested on the same examples, so both say the same words.
  type Example = {name: string; told: string | string[][]; unit?: 'days' | 'weeks'; units?: number[]; mean?: (string | null)[]; reserve?: string | null; chance?: (string | null)[]; pairs?: number; known?: number; no_spread?: number[]; no_trade?: Record<string, number>};
  it.each(sameAnswers as unknown as Example[])('are told as in the report: $name', ({told, unit, units, mean, reserve, chance, pairs, known, no_spread, no_trade}) => {
    const trades = structuredClone(one.trades!), net = trades.net!;
    if (no_trade) Object.assign(trades, {trades: 0, entries: Object.values(no_trade).reduce((sum, n) => sum + n, 0), no_trade});
    else if (no_spread) Object.assign(trades, {net: null, yearsWithoutSpread: no_spread});
    else if (known === 0) net.known = 0;
    else {
      trades.interval_unit = unit!;
      [net.mean_ci_low_r, net.mean_r, net.mean_ci_high_r] = mean!;
      net.reserve = reserve === undefined ? null : {pips: '0.5', mean_ci_low_r: reserve};
      [net.against.difference_ci_low_r, net.against.difference_r, net.against.difference_ci_high_r] = chance!;
      [net.units, net.against.units] = units!;
      if (pairs !== undefined) net.against.pairs = pairs;
    }
    const found = text.answers(trades);
    expect(typeof found === 'string' ? found : found.map(({question, answer, text}) => [question, answer, text])).toEqual(told);
  });
  it('tell whether anything is left after the spread', () => {
    expect(own(-.22, -.16, -.11)).toEqual(['Ні, втрачає', 'У середньому −0,16R на угоду. Навіть з урахуванням випадковості середнє нижче нуля: від −0,22R до −0,11R.', 'negative']);
    expect(own(.05, .16, .27)).toEqual(['Так, на цій історії',
      'У середньому +0,16R на угоду. З урахуванням випадковості середнє вище нуля: від +0,05R до +0,27R. Комісію, своп і прослизання не враховано.', 'positive']);
    expect(own(-.117, .0041, .146)).toEqual(['Не видно', 'Середнє біля нуля: +0,004R на угоду. З урахуванням випадковості воно лежить десь від −0,12R до +0,15R.', 'neutral']);
    expect(own(-.29, -.15, .003)).toEqual(['Не видно',
      'Поки в мінусі: у середньому −0,15R на угоду. Але за цими угодами це не відрізнити від випадковості: середнє лежить десь від −0,29R до +0,003R.', 'neutral']);
    expect(own(-.003, .15, .29)).toEqual(['Не видно',
      'Поки в плюсі: у середньому +0,15R на угоду. Але за цими угодами це не відрізнити від випадковості: середнє лежить десь від −0,003R до +0,29R.', 'neutral']);
  });
  it('draw the lines on the exact numbers, not on the rounded ones', () => {
    const word = (mean: number) => own(-.3, mean, .3)[1].split(':')[0];
    expect([0, .0499, -.0499, .049999999999, -.049999999999].map(word)).toEqual(Array(5).fill('Середнє біля нуля'));
    expect([.05, -.05].map(word)).toEqual(['Поки в плюсі', 'Поки в мінусі']);
    // An edge exactly at zero is still inside; the next number is not.
    for (const answer of [own, chance]) {
      expect([answer(0, .1, .2), answer(-.2, -.1, 0), answer(0, 0, 0)].map(([a]) => a)).toEqual(Array(3).fill('Не видно'));
      expect([answer(1e-12, .1, .2), answer(-.2, -.1, -1e-12)].map(([, , tone]) => tone)).toEqual(['positive', 'negative']);
    }
  });
  it('tell whether it is better than random entries', () => {
    expect(chance(-.013, .119, .249)).toEqual(['Не видно', 'Різниця +0,12R на угоду, але її може дати й випадковість: вона лежить десь від −0,01R до +0,25R.', 'neutral']);
    expect(chance(.02, .12, .25)).toEqual(['Так, на цій історії', 'У середньому на +0,12R на угоду. З урахуванням випадковості різниця вище нуля: від +0,02R до +0,25R.', 'positive']);
    expect(chance(-.25, -.12, -.02)).toEqual(['Ні, гірший', 'Різниця −0,12R на угоду, увесь діапазон нижче нуля: від −0,25R до −0,02R.', 'negative']);
  });
  it('are green about chance only while something is left after the spread', () => {
    const sides = {yes: [.1, .2, .3], no: [-.3, -.2, -.1], unseen: [-.1, .1, .3]}, of = (side: keyof typeof sides) => sides[side].map(r);
    const tones = (a: (string | null)[], b: (string | null)[]) => told(a, b).map(({answer, tone}) => [answer.split(',')[0], tone]);
    expect(tones(of('yes'), of('yes'))).toEqual([['Так', 'positive'], ['Так', 'positive']]);
    for (const own of [of('no'), of('unseen'), none]) expect(tones(own, of('yes'))[1]).toEqual(['Так', 'neutral']);
    // Any other answer keeps its colour, whatever the first one is.
    for (const own of [of('yes'), of('no'), of('unseen'), none])
      expect([of('no'), of('unseen'), none].map(chance => tones(own, chance)[1][1])).toEqual(['negative', 'neutral', 'neutral']);
  });
  it('explain a «Так» by luck once, with the number of checks when it is known', () => {
    const yes = [.1, .2, .3].map(r), both = told(yes, yes), first = told(yes, any), second = told(any, yes);
    for (const [checks, said] of attempts.luck as [number | null, string][]) for (const answers of [both, first, second]) expect(text.luckText(answers, checks)).toBe(said);
    expect([told(any, any), told([-.3, -.2, -.1].map(r), none), 'Угод немає, тому результату немає.'].map(answers => text.luckText(answers, 21))).toEqual([null, null, null]);
  });
  it('say how many days or weeks are missing', () => {
    for (const [interval_unit, name] of [['days', 'днів'], ['weeks', 'тижнів']] as const) expect(told(none, none, {interval_unit})).toEqual([
      {question: 'Чи заробляє після спреду?', answer: 'Ще не видно', text: `Для висновку замало ${name} з угодами: 12, потрібно щонайменше 30.`, tone: 'neutral', range: null},
      {question: 'Чи кращий за випадкові входи?', answer: 'Ще не видно', text: `Для висновку замало ${name} з порівняними угодами: 11, потрібно щонайменше 30.`, tone: 'neutral', range: null}]);
  });
  it('give the ruler the saved numbers', () => {
    expect(told([r(-.2), r(-.1), r(.1)], any).map(a => a.range)).toEqual([{low: r(-.2), mean: r(-.1), high: r(.1)}, {low: any[0], mean: any[1], high: any[2]}]);
  });
  it('are one line and a mark in the list of runs', () => {
    const [low, middle, high] = ['-0.300000000000', '-0.160000000000', '-0.000000000001'], zero = '0.000000000000', plus = (value: string) => value.replace('-', '');
    const row = {trades: 66, after_spread: true, mean_r: middle, mean_ci_low_r: low, mean_ci_high_r: high, difference_r: null, difference_ci_low_r: null, difference_ci_high_r: null, reserve: null};
    const short = (changes: object) => text.resultShort({candidates: 131, reached: null, trades: {...row, ...changes}});
    expect(short({})).toEqual({text: '−0,16R на угоду', mark: {text: 'Втрачає', tone: 'negative'}});
    expect(short({mean_r: plus(middle), mean_ci_low_r: plus(high), mean_ci_high_r: plus(low)})).toEqual({text: '+0,16R на угоду', mark: {text: 'Заробляє', tone: 'positive'}});
    // A range that only touches zero has no colour, on either side.
    for (const edge of [{mean_ci_high_r: zero}, {mean_r: plus(middle), mean_ci_low_r: zero, mean_ci_high_r: plus(low)}, {mean_ci_high_r: plus(high)}])
      expect(short(edge).mark).toEqual({text: 'Не видно', tone: 'neutral'});
    expect(short({mean_ci_low_r: null, mean_ci_high_r: null})).toEqual({text: '−0,16R на угоду', mark: {text: 'Ще не видно', tone: 'neutral'}});
    expect(short({after_spread: false, mean_ci_low_r: null, mean_ci_high_r: null})).toEqual({text: '−0,16R на угоду до витрат', mark: null});
    expect(short({trades: 0, mean_r: null, mean_ci_low_r: null, mean_ci_high_r: null})).toEqual({text: 'Угод немає', mark: null});
    expect(short({mean_r: null, mean_ci_low_r: null, mean_ci_high_r: null})).toEqual({text: 'Завершення жодної угоди не відоме, тому результату немає.', mark: null});
    expect(text.resultShort({candidates: 131, reached: 68})).toEqual({text: 'Доходила до цілі: 68 з 131 випадку (51,9%) · не в R', mark: null});
    expect(text.resultShort({candidates: 0, reached: 0})).toEqual({text: 'Випадків не знайдено', mark: null});
  });
  it('have the mark that is the answer of the result screen', () => {
    const ranged = (low: number, reserve: number | null) => {
      const trades = structuredClone(one.trades!);
      Object.assign(trades.net!, {mean_ci_low_r: r(low), mean_r: r(.2), mean_ci_high_r: r(.3), reserve: reserve === null ? null : {pips: '0.5', mean_ci_low_r: r(reserve)}});
      return {trades};
    };
    for (const {trades} of [one, years, ranged(.1, null), ranged(.1, .05), ranged(.1, 0), ranged(.1, -.05), ranged(-.1, -.2)]) {
      const {net} = trades!, [own] = text.answers(trades!) as text.Answer[], said = {'Так, на цій історії': 'Заробляє', 'Ні, втрачає': 'Втрачає'}[own.answer] ?? own.answer;
      expect(text.resultShort({candidates: 131, reached: null, trades: {trades: trades!.trades, after_spread: true, mean_r: net!.mean_r, mean_ci_low_r: net!.mean_ci_low_r, mean_ci_high_r: net!.mean_ci_high_r,
        difference_r: null, difference_ci_low_r: null, difference_ci_high_r: null, reserve: net!.reserve}}).mark).toEqual({text: said, tone: own.tone});
    }
  });
  it('say why there is no answer', () => {
    const none = (changes: Partial<Trades>) => text.answers({...one.trades!, ...changes});
    expect(none({net: null, yearsWithoutSpread: [2021]})).toContain('немає спреду за роки: 2021');
    expect(none({trades: 0})).toBe('Угод немає, тому результату немає.');
    expect(none({net: {...one.trades!.net!, known: 0}})).toContain('не відоме');
    const alone = structuredClone(one.trades!);
    alone.net!.against.pairs = 0;
    expect((text.answers(alone) as text.Answer[])[1]).toMatchObject({answer: 'Невідомо', text: 'Жодну угоду немає з чим порівняти.', tone: 'neutral', range: null});
  });
  it('tell the reserve, the years, the layers and the history', () => {
    const ranged = {...one.trades!.net!, mean_ci_low_r: r(-.6), mean_ci_high_r: r(-.2)};
    expect(text.reserve({...one.trades!, net: ranged})).toBe('Запасу на комісію немає: після спреду сетап уже не в плюсі.');
    expect(text.reserve({...one.trades!, net: {...ranged, break_even_pips: '0.755000000000'}})).toContain('Запас понад спред — 0,76 піпса');
    // Without a range the mean says nothing yet.
    for (const break_even_pips of ['0.755000000000', '-0.1']) expect(text.reserve({...one.trades!, net: {...ranged, mean_ci_low_r: null, mean_ci_high_r: null, break_even_pips}})).toBeNull();
    expect(text.onePip(one.trades!)).toBe('Комісія й прослизання разом 1 піпс на угоду — і середній результат стає −1,13R.');
    expect(text.onePip({...one.trades!, net: null})).toBeNull();
    expect(text.endsShort(one.trades!)).toMatch(/^стоп 56 · ціль \d+/);
    expect(text.layerShort(one.tradesContext!.layers[0], one.trades!)).toBe('замало днів для висновку');
    expect(text.tradesHeadline(one.summary.candidates, one.trades!)).toBe('Із 131 випадку до входу дійшли 77, угод — 66');
    expect(text.tradeYearsText(years.years!.map(y => y.trades!))).toMatch(/^Після спреду в плюсі \d з 2 років\. Окремий рік — ще не висновок\.$/);
    expect(text.yearsAgainstText(years.years!.map(y => y.trades!))).toMatch(/^Кращий за випадкові входи в \d з 2 років\.$/);
    expect(text.tradeYearsText([one.trades!])).toContain('0 з 1 року');
    expect(text.tradeYearsText([{...one.trades!, net: null}])).toBe('У файлі немає спреду, тому результату після спреду за роками немає.');
    expect(text.layerAnswer(one.tradesContext!.layers[0], one.trades!)).toContain('Замало днів для висновку: із виконаною умовою 3');
    expect(text.reasonText(sweep, body.plan!, 'spread')).toBe('Стоп не більший за спред');
    const row = {trades: 66, after_spread: true, mean_r: r(-.426), mean_ci_low_r: null, mean_ci_high_r: null, difference_r: r(.1), difference_ci_low_r: null, difference_ci_high_r: null, reserve: null};
    expect(text.tradesSummary(row)).toBe('Угод 66 · у середньому −0,43R після спреду · різниця з випадковими +0,10R (замало даних для інтервалу)');
    expect(text.tradesSummary({...row, after_spread: false, difference_r: null})).toContain('до витрат, спреду у файлі немає');
    expect(text.tradesSummary({...row, trades: 0})).toBe('Угод немає');
  });
});
