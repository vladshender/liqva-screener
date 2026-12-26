import type { Page } from '@playwright/test';

const item = (page: Page, name: string) => page.getByRole('navigation').getByRole('button', {name, exact:true});
/** Opens a section by the menu; the rarely used ones are inside «Інше», which is closed at first. */
export async function openSection(page: Page, name: 'Перевірка сетапів' | 'Дані' | 'Події' | 'Графіки ринку') {
  const more = item(page, 'Інше');
  if ((name === 'Події' || name === 'Графіки ринку') && await more.getAttribute('aria-expanded') === 'false') await more.click();
  await item(page, name).click();
}
export const currentSection = (page: Page) => page.getByRole('navigation').locator('[aria-current=page]');
