import { expect, type Page } from '@playwright/test';

const item = (page: Page, name: string) => page.getByRole('navigation').getByRole('button', {name, exact:true});
/** Opens a section by the menu; the rarely used ones are inside «Інше», which is closed at first. */
export async function openSection(page: Page, name: 'Перевірка сетапів' | 'Дані' | 'Події' | 'Графіки ринку') {
  const more = item(page, 'Інше');
  if ((name === 'Події' || name === 'Графіки ринку') && await more.getAttribute('aria-expanded') === 'false') await more.click();
  await item(page, name).click();
}
export const currentSection = (page: Page) => page.getByRole('navigation').locator('[aria-current=page]');
/** Series, sync and local import for charts and crypto are in the block of «Дані» that is closed unless charts or events led there. */
export async function openChartData(page: Page, url?: string) {
  if (url) await page.goto(url); else await openSection(page, 'Дані');
  const block = page.locator('details.data-more');
  await block.waitFor();
  const isOpen = () => block.evaluate(node => (node as HTMLDetailsElement).open);
  // The block opens by itself for an unfinished work, maybe just before this click, which would close it.
  await expect(async () => { if (!await isOpen()) await block.locator(':scope > summary').click(); expect(await isOpen()).toBe(true); }).toPass();
}
