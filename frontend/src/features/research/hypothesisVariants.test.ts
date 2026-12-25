import { describe, expect, it } from 'vitest';
import { ApiError } from '../../api/client';
import traded from '../../api/fixtures/hypothesis/trades.json';
import recorded from '../../api/fixtures/hypothesis/variants.json';
import { parseCatalogue, UnknownSetup } from '../../api/hypotheses';
import { parseVariants, type VariantComparison } from '../../api/hypothesisVariants';
import { changeText, intervalText, ownAnswer, refusalText, tableRows, variantsProblem, verdictText, yearsBetter } from './hypothesisVariantsText';

const {setups, conditions} = parseCatalogue(traded.catalogue), id = (n: number) => `00000000-0000-0000-0000-00000000000${n}`;
const years = parseVariants(recorded.years, setups, [id(2), id(4)]).comparison!, two = parseVariants(recorded.setups, setups, [id(6), id(7)]).comparison!;
const bare = parseVariants(recorded.bare, setups, [id(2), id(3)]).comparison!;
const changes = (value: VariantComparison) => value.changes.map(change => changeText(change, setups, value.was, value.became, conditions));

describe('the comparison in words', () => {
  it('names only what was changed', () => {
    expect(changes(years)).toEqual([['Чекати зняття', '24 свічки · 24 год торгів', '8 свічок · 8 год торгів'], ['Ціль у ризиках, R', '2', '3']]);
    expect(changes(two)[0]).toEqual(['Сетап', 'Зняття ліквідності', 'FVG → повернення → відбиття']);
    expect(changes(two).slice(1).every(([, was, became]) => (was === 'немає') !== (became === 'немає'))).toBe(true);
  });
  it('says no more than the interval allows', () => {
    expect(verdictText(years)).toMatchObject({title: 'Різниці не видно'});
    expect(verdictText({...years, verdict: 'better'}).title).toBe('Стало краще');
    expect(verdictText({...years, verdict: 'worse'}).title).toBe('Стало гірше');
    expect(verdictText(two)).toEqual({title: 'Замало даних', text: 'Інтервалу немає, тому сказати, який варіант кращий, не можна. Днів з угодами: було 8, стало 7; потрібно щонайменше по 30.'});
    expect(verdictText({...two, unit: 'weeks'}).text).toContain('Тижнів з угодами: було 8, стало 7');
    expect(verdictText(bare)).toEqual({title: 'Висновку немає', text: 'У файлі немає спреду. Результату після витрат порахувати не можна, тому нижче лише числа до витрат.'});
    expect(intervalText(years, years.difference)).toBe('95% інтервал від −0,11R до +0,05R');
    expect(intervalText(two, two.difference)).toBe('інтервалу немає');
    expect(intervalText(two, {...two.against, became: 6})).toBe('інтервалу немає. Днів з угодами: було 8, стало 6; потрібно щонайменше по 30.');
  });
  it('tells whether the later run is profitable apart from being better', () => {
    expect(ownAnswer({...years, verdict: 'better'})).toMatchObject({answer: 'Ні', text: 'у середньому −0,17R на угоду, 95% інтервал нижче нуля.'});
    expect(ownAnswer(two).answer).toBe('Ще не видно');
    expect(ownAnswer(bare).answer).toBe('Невідомо');
  });
  it('has every number of the table for both runs', () => {
    const rows = tableRows(years);
    expect(rows.map(([name]) => name)).toEqual(['Угод', 'Із невідомим кінцем, після спреду', 'Середній R до витрат', 'Середній R після спреду', 'Ще +0,5 піпса', 'Ще +1 піпс', 'Ще +1,5 піпса',
      'Запас на витрати понад спред, піпси', 'Медіана R після спреду', 'Прибуткових після спреду', 'Медіана стопа, піпси', 'Сума R після спреду']);
    expect(rows[0].slice(1).map(text => text.replace(/\s/g, ' '))).toEqual(['1 102', '819']);
    expect(rows[3]).toEqual(['Середній R після спреду', '−0,15R', '−0,17R']);
    expect(rows[7].slice(1)).toEqual(['немає', 'немає']);
    expect(rows.at(-1)).toEqual(['Сума R після спреду', '−160,80R', '−141,85R']);
  });
  it('shows the numbers before the costs when there is no spread', () => {
    const rows = Object.fromEntries(tableRows(bare).map(([name, ...values]) => [name, values]));
    expect(rows['Середній R до витрат']).toEqual(['−0,17R', '−0,25R']);
    expect(rows['Середній R після спреду']).toEqual(['немає спреду', 'немає спреду']);
    expect(rows['Сума R до витрат']).toEqual(['−4,04R', '−6,04R']);
    expect(rows).toHaveProperty('Медіана R до витрат');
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
