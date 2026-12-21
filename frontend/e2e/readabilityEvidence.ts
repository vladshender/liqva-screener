import { expect, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';

export async function readabilityEvidence(page: Page, name: string, widths = [1440, 1280, 1024]) {
  const path = process.env.LIQVA_READABILITY_EVIDENCE;
  const viewport = page.viewportSize();
  if (path) mkdirSync(path, {recursive: true});
  try {
    for (const width of widths) {
      await page.setViewportSize({width, height: 900});
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      if (path) await page.screenshot({path: resolve(path, `${name}-${width}.png`), fullPage: true, animations: 'disabled'});
    }
  } finally {
    if (viewport) await page.setViewportSize(viewport);
  }
}
