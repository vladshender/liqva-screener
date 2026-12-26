// The browser half of build_instruction.py: walks the real application once and takes the pictures.
// Prints one JSON object {name: {image, width, height, alt, marks: [[x%, y%]], text}} into the file it is given.
import { writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';

const [, , root, target] = process.argv, url = process.env.LIQVA_INSTRUCTION_URL;
process.env.PLAYWRIGHT_BROWSERS_PATH ??= resolve(root, '.cache', 'ms-playwright');
const { chromium } = createRequire(resolve(root, 'frontend', 'package.json'))('@playwright/test');

const SCALE = 1.3, QUALITY = 0.55, EDGE = 22;
const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1100, height: 900 }, deviceScaleFactor: SCALE, locale: 'uk-UA' });
const page = await context.newPage(), encoder = await context.newPage();
page.setDefaultTimeout(15_000);
const errors = [];
page.on('pageerror', error => errors.push(String(error)));
const shots = {};

const main = page.locator('main');
const button = name => page.getByRole('button', { name, exact: true });
const field = name => page.getByRole('combobox', { name, exact: true });
const words = (text, scope = main) => scope.getByText(text).filter({ visible: true }).first();
const panel = name => page.getByRole('region', { name, exact: true });
const card = text => words(text).locator('xpath=ancestor::section[1]');
const section = name => page.getByRole('navigation').getByRole('button', { name, exact: true });

/** PNG to WebP by the browser itself: no image library is needed. */
const webp = png => encoder.evaluate(async ([data, quality]) => {
  const image = new Image();
  image.src = `data:image/png;base64,${data}`;
  await image.decode();
  const canvas = document.createElement('canvas');
  [canvas.width, canvas.height] = [image.width, image.height];
  canvas.getContext('2d').drawImage(image, 0, 0);
  return canvas.toDataURL('image/webp', quality);
}, [png.toString('base64'), QUALITY]);

/**
 * One picture from the top of `from` to the bottom of `to`, as wide as `area`, or the whole window.
 * A number stands at the left or right edge of the real element: marks are [locator, side].
 */
async function take(name, alt, marks, { from, to, area = main, gap = 14, whole = false } = {}) {
  await page.evaluate(() => { document.activeElement?.blur(); scrollTo(0, 0); });
  await page.mouse.move(0, 0);
  await page.waitForTimeout(400);
  const box = async locator => {
    const value = await locator.first().boundingBox({ timeout: 2_000 });
    if (!value) throw new Error(`an element of the picture is not on the screen: ${locator}`);
    return value;
  };
  let clip = { x: 0, y: 0, width: 1100, height: 780 };
  if (!whole) {
    const across = await box(area), top = Math.max(0, (await box(from)).y - gap), last = await box(to);
    clip = { x: across.x - EDGE, y: top, width: Math.min(1100 - across.x + EDGE, across.width + 2 * EDGE), height: last.y + last.height + 14 - top };
  }
  const places = [];
  for (const [locator, side = 'left'] of marks) {
    const b = await box(locator);
    const x = side === 'left' ? Math.max(13, b.x - 17) : b.x + b.width + 16;
    const y = b.y + Math.min(b.height / 2, 20);
    const place = [(x - clip.x) / clip.width * 100, (y - clip.y) / clip.height * 100].map(v => Math.round(v * 100) / 100);
    if (place.some(v => v < 0 || v > 100)) throw new Error(`number ${places.length + 1} is outside the picture`);
    places.push(place);
  }
  const image = await webp(await page.screenshot({ clip, fullPage: true }));
  shots[name] = { image, width: Math.round(clip.width), height: Math.round(clip.height), alt, marks: places, text: await page.locator('body').innerText() };
}

/** A page that changed is reported once, with everything that no longer fits. */
const shoot = (name, ...rest) => take(name, ...rest).catch(error => errors.push(`${name}: ${error.message}`));
const ready = () => page.waitForURL(/hypothesis_run=/, { timeout: 120_000 }).then(() => words('Що показала історія').waitFor());

await page.goto(url);
await words('FX-даних ще немає').waitFor();
await shoot('start', 'Застосунок одразу після першого запуску', [
  [section('Перевірка сетапів'), 'right'], [section('Дані'), 'right'], [words('FX-даних ще немає')],
], { whole: true });

await section('Дані').click();
await button('Імпортувати').waitFor();
await words('Вибрано 3 файли').waitFor();
await shoot('import', 'Розділ «Дані» з трьома новими файлами', [
  [field('Сервер MT5'), 'right'], [words('EURUSD · 02.01.2023'), 'right'], [button('Імпортувати')],
], { from: panel('Уже завантажено').or(words('Уже завантажено')), to: button('Імпортувати') });
await button('Імпортувати').click();
await words('Готово: імпортовано 3 файли').waitFor({ timeout: 180_000 });
await words('2023–2025').waitFor();
await shoot('loaded', 'Розділ «Дані» після імпорту', [
  [words('2023–2025')], [page.getByRole('columnheader', { name: 'Неповні роки' })], [words('Готово: імпортовано 3 файли')],
], { from: words('Уже завантажено'), to: words(/Додано .* барів/) });

await section('Перевірка сетапів').click();
await field('Сетап').selectOption('Зняття рівня сесії');
await field('Ціль').selectOption('2R · відстань до стопа × 2');
await words('Стоп — найдальша ціна').waitFor();
await shoot('setup', 'Форма: сетап, ціль і три речення під ними', [
  [field('Сетап')], [field('Ціль'), 'right'], [words('Рівень — низ вибраних годин')], [words('Стоп — найдальша ціна')], [words('Ціль — удвічі далі')],
], { from: words('Нова перевірка'), to: words('Як працює сетап і вихід з угоди'), area: card('Нова перевірка') });
await shoot('years', 'Форма: пара, напрям, години рівня й роки', [
  [field('Валютна пара')], [button('Short · вниз'), 'right'], [button('Час Лондона')], [button('2023')], [button('Запустити')],
], { from: words('Валютна пара'), to: words('Цей сетап ще не перевіряли'), area: card('Нова перевірка') });

await button('Запустити').click();
await page.waitForURL(/hypothesis_job=/);
await words(/рік 1 із 3/).waitFor();
await shoot('running', 'Хід розрахунку', [
  [words(/рік 1 із 3/)], [words('Коли розрахунок закінчиться')], [button('Скасувати запуск'), 'right'],
], { from: words(/рік 1 із 3/), to: button('Скасувати запуск'), area: card(/рік 1 із 3/) });
await ready();
const first = page.url();
await shoot('result', 'Результат першого запуску: дві відповіді', [
  [words('R — ризик на угоду')], [words('Діапазон показує')], [words('Ні, втрачає')], [words(/^Ні, гірший$/)],
], { from: page.getByRole('heading', { level: 2 }), to: words('Випадковий вхід — інша') });
await shoot('limits', 'Межі результату й кількість спроб', [
  [words('Спред уже враховано')], [words('Комісію, прослизання і своп')], [words('Перевірено 1 варіант')], [button('Відкрити угоди')],
], { from: words('Межі цього результату'), to: words('Кожна нова спроба збільшує') });

await button('Відкрити угоди').click();
await field('Порядок').selectOption('Від найгіршої');
await words('від найгіршої · час MT5').waitFor();
const rows = page.locator('main tbody tr');
await shoot('trades', 'Список угод від найгіршої', [
  [field('Порядок'), 'right'], [rows.first().getByRole('button')], [rows.first().locator('td').last(), 'right'],
], { from: page.getByRole('heading', { level: 2 }), to: rows.nth(8) });
await rows.first().getByRole('button').click();
await words('Де знайти.').waitFor();
await shoot('trade', 'Одна угода крок за кроком', [
  [words(/^Чому −/)], [words('Рівень сесії')], [words('Повернення')], [words('Вихід: стоп')], [words('Де знайти.')],
], { from: page.locator('main thead').first(), to: words('Де знайти.'), gap: 0 });

await button('← До результату').click();
await button('Змінити одне').click();
await field('Таймфрейм входу').selectOption('15 хв');
await words('Уже перевірено 1 варіант').waitFor();
await shoot('change', 'Та сама форма з одним зміненим полем', [
  [field('Таймфрейм входу')], [button('Запустити')], [words('Уже перевірено 1 варіант')],
], { from: words('Валютна пара'), to: words('Уже перевірено 1 варіант'), area: card('Нова перевірка') });
await button('Запустити').click();
await ready();
if (page.url() === first) throw new Error('the second run did not open');
await shoot('second', 'Результат другого запуску', [
  [button('Порівняти з іншим запуском')], [words('Ні, втрачає')], [words(/^Не видно$/)],
], { from: page.getByRole('heading', { level: 2 }), to: words('Випадковий вхід — інша') });
await words('Параметри, звіт для агента').click();
await shoot('report', 'Де взяти звіт для агента', [
  [words('Параметри, звіт для агента')], [button('Зберегти звіт').or(page.getByRole('link', { name: 'Зберегти звіт', exact: true }))],
], { from: words('Угоди', main.getByRole('heading', { name: 'Угоди', exact: true }).locator('..')), to: words('Години рівня', panel('Результат перевірки').locator('dl')) });

await button('Порівняти з іншим запуском').click();
const other = page.getByRole('link', { name: /^Порівняти з: / });
await shoot('pick', 'Вибір запуску для порівняння', [[button('Порівняти з іншим запуском')], [other, 'right']],
  { from: page.getByRole('heading', { level: 2 }), to: words('Спершу запуски того самого сетапу') });
await other.click();
await words('Чи стало краще?').waitFor();
await shoot('compare', 'Порівняння двох запусків', [
  [words('Таймфрейм входу')], [words('Так, на цій історії')], [words('Ні, втрачає')], [words(/^Зміни не видно$/)],
], { from: words('Порівняння двох запусків'), to: words('Що більше варіантів перебрано'), gap: 4 });

await page.goto(new URL('/?view=research&tab=hypothesis&hypothesis_view=runs', url).href);
await words('За сетапами').click();
await words('Навіть якщо сетап нічого не дає').waitFor();
await shoot('runs', 'Усі збережені запуски', [
  [words('Разом перевірено 2 варіанти')], [words('Навіть якщо сетап нічого не дає')], [field('Сетап')], [page.locator('main tbody tr').first(), 'right'],
], { from: page.getByRole('heading', { level: 2 }), to: page.locator('main tbody tr').last() });
await section('Перевірка сетапів').click();
await field('Сетап').waitFor();
await page.waitForTimeout(800);
await shoot('home', 'Головна сторінка: форма й останні перевірки', [
  [words('Нова перевірка'), 'right'], [words('Останні перевірки'), 'right'], [section('Дані'), 'right'],
], { whole: true });

await browser.close();
if (errors.length) { console.error(errors.join('\n')); process.exit(1); }
writeFileSync(target, JSON.stringify(shots));
