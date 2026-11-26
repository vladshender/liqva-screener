import { expect, test } from '@playwright/test';

test('local build reaches backend health', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Liqva Screener' })).toBeVisible();
  await expect(page.getByRole('status')).toHaveAttribute('title', 'Локальний сервер працює');
  await page.screenshot({ path: 'test-results/dev-01.png', fullPage: true });
});
