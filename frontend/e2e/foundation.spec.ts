import { expect, test } from '@playwright/test';

test('local build reaches backend health', {tag: '@smoke'}, async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Liqva Research' })).toBeVisible();
  await expect(page.getByRole('banner').getByRole('status')).toHaveAttribute('title', 'Локальний сервер працює');
  await page.screenshot({ path: 'test-results/dev-01.png', fullPage: true });
});
