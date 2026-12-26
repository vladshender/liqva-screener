import { describe, expect, it } from 'vitest';
import { ApiError } from '../../api/client';
import traded from '../../api/fixtures/hypothesis/trades.json';
import recorded from '../../api/fixtures/hypothesis/variants.json';
import { parseCatalogue, UnknownSetup } from '../../api/hypotheses';
import { parseVariants, type VariantComparison } from '../../api/hypothesisVariants';
import { againstAnswer, betterAnswer, changeText, groupsShort, ownAnswer, refusalText, tableRows, variantsProblem, yearsBetter } from './hypothesisVariantsText';
import { answers, inR } from './hypothesisTradesText';

const {setups, conditions} = parseCatalogue(traded.catalogue), id = (n: number) => `00000000-0000-0000-0000-00000000000${n}`;
const years = parseVariants(recorded.years, setups, [id(2), id(4)]).comparison!, two = parseVariants(recorded.setups, setups, [id(6), id(7)]).comparison!;
const bare = parseVariants(recorded.bare, setups, [id(2), id(3)]).comparison!;
const changes = (value: VariantComparison) => value.changes.map(change => changeText(change, setups, value.was, value.became, conditions));

type Answer = Exclude<ReturnType<typeof answers>, string>[number];
describe('the comparison in words', () => {
  it('names only what was changed', () => {
    expect(changes(years)).toEqual([['Чекати зняття', '24 свічки · 24 год торгів', '8 свічок · 8 год торгів'], ['Ціль у ризиках, R', '2', '3']]);
    expect(changes(two)[0]).toEqual(['Сетап', 'Зняття ліквідності', 'FVG → повернення → відбиття']);
    expect(changes(two).slice(1).every(([, was, became]) => (was === 'немає') !== (became === 'немає'))).toBe(true);
  });
  /** The answer for a range with these ends; the parser asks the same verdict of the server. */
  const ranged = (low: string, high: string) => {
    const answer = structuredClone(recorded.years), {comparison} = answer.data, units = (v: string) => BigInt(v.replace('.', ''));
    Object.assign(comparison.difference, {difference_ci_low_r: low, difference_ci_high_r: high});
    comparison.verdict = units(low) > 0n ? 'better' : units(high) < 0n ? 'worse' : 'no_difference';
    return betterAnswer(parseVariants(answer, setups, [id(2), id(4)]).comparison!);
  };
  const chance = '«Стало» мінус «Було»: −0,03R на угоду. З урахуванням випадковості різниця', more = 'Більше число саме по собі не робить варіант кращим.';
  it.each<[string, string, string, string, string, string]>([
    ['above zero', '0.010000000000', '0.030000000000', 'Так, на цій історії', 'positive', `${chance} вище нуля: від +0,01R до +0,03R.`],
    ['a digit above zero', '0.000000000001', '0.030000000000', 'Так, на цій історії', 'positive', `${chance} вище нуля: від +0,000000000001R до +0,03R.`],
    ['from zero itself', '0.000000000000', '0.030000000000', 'Різниці не видно', 'neutral', `${chance} лежить десь від 0R до +0,03R. ${more}`],
    ['up to zero itself', '-0.030000000000', '0.000000000000', 'Різниці не видно', 'neutral', `${chance} лежить десь від −0,03R до 0R. ${more}`],
    ['zero inside', '-0.010000000000', '0.030000000000', 'Різниці не видно', 'neutral', `${chance} лежить десь від −0,01R до +0,03R. ${more}`],
    ['below zero', '-0.030000000000', '-0.010000000000', 'Ні, стало гірше', 'negative', `${chance} нижче нуля: від −0,03R до −0,01R.`],
  ])('a range %s', (_name, low, high, answer, tone, text) => {
    expect(ranged(low, high)).toEqual({question: 'Чи стало краще?', answer, tone, text, range: null});
  });
  it('without a range or a spread there is no conclusion, and the number stays', () => {
    expect(betterAnswer(two)).toMatchObject({answer: 'Ще не видно', tone: 'neutral', text: '«Стало» мінус «Було»: +1,02R на угоду. Днів з угодами: було 8, стало 7; потрібно щонайменше по 30.'});
    expect(betterAnswer({...two, unit: 'weeks'}).text).toContain('Тижнів з угодами: було 8, стало 7');
    expect(betterAnswer(bare)).toMatchObject({answer: 'Висновку немає', tone: 'neutral', text: 'У файлі немає спреду. Результату після витрат порахувати не можна, тому нижче лише числа до витрат.'});
  });
  it('the same trades are told whatever else is missing', () => {
    for (const value of [years, two, bare]) expect(betterAnswer({...value, unchanged: true, became: {...value.became, trades: {...value.became.trades, trades: 436}}})).toEqual({question: 'Чи стало краще?', answer: 'Ця зміна нічого не змінила',
      tone: 'neutral', range: null, text: 'Усі 436 угод ті самі, з тим самим результатом. Кількість перевірених варіантів усе одно зросла.'});
  });
  it('tells whether the later run is profitable in the words of its result', () => {
    expect(ownAnswer({...years, verdict: 'better'})).toEqual({...answers(years.became.trades)[0] as Answer, question: 'Чи заробляє сам варіант «Стало»?', range: null});
    expect(ownAnswer(years)).toMatchObject({answer: 'Ні, втрачає', tone: 'negative'});
    expect(ownAnswer(two)!.answer).toBe('Ще не видно');
    expect(ownAnswer(bare)).toBeNull();
  });
  it('tells how the edge over random entries changed', () => {
    const at = (low: string | null, high: string | null) => { const told = againstAnswer({...years, against: {...years.against, difference_r: '-0.010000000000', difference_ci_low_r: low, difference_ci_high_r: high}})!; return `${told.answer}: ${told.text}`; };
    expect(at('-0.050000000000', '0.030000000000')).toBe('Зміни не видно: −0,01R, десь від −0,05R до +0,03R.');
    expect(at('0.000000000000', '0.030000000000')).toMatch(/^Зміни не видно/);
    expect(at('0.010000000000', '0.030000000000')).toBe('Зросла: −0,01R, від +0,01R до +0,03R.');
    expect(at('-0.050000000000', '-0.030000000000')).toBe('Зменшилася: −0,01R, від −0,05R до −0,03R.');
    expect(at(null, null)).toMatch(/^Ще не видно: −0,01R\. Днів з угодами: було \d+, стало \d+; потрібно щонайменше по 30\.$/);
    expect(againstAnswer(bare)).toBeNull();
  });
  it('has five numbers first and every other one below them', () => {
    const {main, others} = tableRows(years);
    expect(main.map(([name]) => name)).toEqual(['Угод', 'Середній результат після спреду', 'Проти випадкових входів', 'Прибуткових угод після спреду', 'Якщо додати 1 піпс витрат на угоду']);
    expect(others.map(([name]) => name)).toEqual(['Із невідомим кінцем, після спреду', 'Середній R до витрат', 'Ще +0,5 піпса', 'Ще +1,5 піпса', 'Запас на витрати понад спред, піпси', 'Медіана R після спреду',
      'Медіана стопа, піпси', 'Сума R після спреду']);
    expect(main[0].slice(1).map(text => text.replace(/\s/g, ' '))).toEqual(['1 102', '819']);
    expect(main[1].slice(1)).toEqual(['−0,15R', '−0,17R']);
    expect(main[2].slice(1)).toEqual([years.was, years.became].map(run => inR(run.trades.net!.against.difference_r)));
    expect(others[4].slice(1)).toEqual(['немає', 'немає']);
    expect(others.at(-1)).toEqual(['Сума R після спреду', '−160,80R', '−141,85R']);
    expect(groupsShort(years.groups)).toBe('спільних 819 · прибрано 283 · додано 0');
  });
  it('shows the numbers before the costs when there is no spread', () => {
    const {main, others} = tableRows(bare);
    expect(main.map(([name]) => name)).toEqual(['Угод', 'Середній результат до витрат', 'Прибуткових угод до витрат']);
    expect(main[1].slice(1)).toEqual(['−0,17R', '−0,25R']);
    expect(others.map(([name]) => name)).toEqual(['Із невідомим кінцем, до витрат', 'Запас на всі витрати, піпси', 'Медіана R до витрат', 'Медіана стопа, піпси', 'Сума R до витрат']);
    expect(others.at(-1)!.slice(1)).toEqual(['−4,04R', '−6,04R']);
    // One run has a spread: its own numbers stay.
    const one = tableRows({...years, after: false, was: {...years.was, trades: {...years.was.trades, net: null}}});
    expect(one.main).toHaveLength(3);
    expect(one.others).toContainEqual(['Середній R після спреду', 'немає спреду', '−0,17R']);
    expect(one.others.map(([name]) => name)).toEqual(expect.arrayContaining(['Ще +0,5 піпса', 'Ще +1 піпс', 'Ще +1,5 піпса']));
  });
  it('counts the years that can be compared', () => {
    expect(yearsBetter(years.years!)).toBe('«Стало» краще у 1 з 3 років.');
    expect(yearsBetter({...years.years!, compared: 2})).toContain('Решту порівняти не можна');
  });
  it('explains every refusal and failure', () => {
    const reasons = ['final', 'no_plan', 'other_instrument', 'other_direction', 'other_period', 'other_data', 'same_variant', 'something_new'].map(refusalText);
    expect(new Set(reasons).size).toBe(reasons.length);
    expect(variantsProblem(new ApiError('hypothesis_variants_mismatch', 409))).toMatchObject({code: 'hypothesis_variants_mismatch', text: expect.stringContaining('не збігаються')});
    expect(variantsProblem(new ApiError('study_unavailable', 409)).text).toContain('відсутні або пошкоджені');
    expect(variantsProblem(new UnknownSetup('x-v1')).text).toContain('невідомий застосунку');
  });
});
