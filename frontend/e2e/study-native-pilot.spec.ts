import { expect, test, type Response } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

// Local PO acceptance uses the retained 03A reference and a disposable copy of pilot-01/run-002/native.
const pilot = process.env.LIQVA_STUDY_PILOT;
const evidence = process.env.LIQVA_STUDY_EVIDENCE;
const api = '/api/v2/research/streamed';
const envelope = async (response: Response) => {
  expect(response.ok()).toBe(true);
  return (await response.json()).data;
};
test('native pilot through the shipped Research UI and durable streamed API', async ({page}) => {
  test.skip(!pilot, 'Requires the retained BTCUSDT owner and an isolated local server');
  test.setTimeout(90_000);
  const frozen = JSON.parse(readFileSync(resolve(pilot!, 'frozen-intent.json'), 'utf8')).body;
  const reference = JSON.parse(readFileSync(resolve(pilot!, 'result-first.json'), 'utf8')).body.data.output;
  const mutations: string[] = [];
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname.startsWith('/api/v2/research/')) {
      mutations.push(new URL(request.url()).pathname);
    }
  });
  const capture = async (name: string) => {
    await page.evaluate(() => window.scrollTo(0, 0));
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (evidence) {
      mkdirSync(evidence, {recursive: true});
      await page.screenshot({path: resolve(evidence, name + '.png'), animations: 'disabled', fullPage: true});
    }
  };
  await page.goto('/?view=research#token=' + process.env.LIQVA_E2E_TOKEN);
  await page.getByRole('button', {name: 'Налаштувати дослідження', exact: true}).click();
  await page.getByRole('button', {name: 'Crypto', exact: true}).click();
  await page.getByLabel('Інструмент і версія даних').selectOption(frozen.revision_id);
  await page.getByLabel('Від (UTC)', {exact: true}).fill('2018-07-21T00:00');
  await page.getByLabel('До (UTC, не включно)', {exact: true}).fill('2018-07-21T00:30');
  await page.getByLabel('Свічок до події').fill('2');
  await page.getByLabel('Свічок після події').fill('2');
  await page.getByLabel('Час оцінки (хв, через кому)').fill('1,3');
  await page.getByLabel('Точки порівняння (UTC μs, необов’язково)').fill(frozen.controls_us.join(','));
  await page.getByText('Додаткові параметри', {exact: true}).click();
  await page.getByLabel('Перетин спостережень').selectOption('reject');
  const preflight = page.waitForResponse(r => new URL(r.url()).pathname === api + '/preflight');
  await page.getByRole('button', {name: 'Перевірити дані'}).click();
  const checked = await preflight;
  const {quality_sha256, ...draft} = frozen;
  expect(checked.request().postDataJSON()).toEqual(draft);
  const proof = await envelope(checked);
  expect(proof).toMatchObject({available: true, reason: null, mode: 'native', quality_sha256,
    protocol_id: reference.protocol_id, input_ref_id: reference.input_ref_id});
  await expect(page.getByText('Перевірку пройдено')).toBeVisible();
  await capture('setup-1440');

  const start = page.waitForResponse(r => new URL(r.url()).pathname === api + '/jobs' && r.request().method() === 'POST');
  await page.getByRole('button', {name: 'Запустити дослідження'}).click();
  const accepted = await start;
  expect(accepted.request().postDataJSON()).toEqual(frozen);
  const job = await envelope(accepted);
  expect(job.mode).toBe('native');
  await expect.poll(() => page.evaluate(() =>
    JSON.parse(sessionStorage.getItem('liqva.study-intent.v1') ?? '{}').job_id)).toBe(job.job_id);
  const ledger = page.waitForResponse(r => new URL(r.url()).pathname === api + '/jobs/' + job.job_id && r.ok());
  await page.reload();
  await ledger;
  const statistics = page.getByRole('tabpanel', {name: 'Статистика'}).getByRole('table');
  // A run that finished before the reload stays a card; one still running opens by itself.
  const openResult = page.getByRole('button', {name: 'Відкрити результат', exact: true});
  await expect(openResult.or(statistics)).toBeVisible({timeout: 60_000});
  if (await openResult.isVisible()) await openResult.click();
  await expect(statistics.locator('tbody tr')).toHaveCount(4, {timeout: 60_000});
  for (const [index, row] of reference.summaries.entries()) {
    if (row.mean_return === null) continue;
    await expect(statistics.locator('tbody tr').nth(index).getByRole('cell').nth(7).locator('span')).toHaveAttribute('title', row.mean_return);
  }
  const runUrl = page.url();
  const runId = new URL(runUrl).searchParams.get('run')!;
  expect(new URL(runUrl).searchParams.get('run_format')).toBe('streamed');
  await capture('statistics-1440');

  await page.getByRole('button', {name: '← До історії'}).click();
  const run = page.locator(`a.research-action-link[href*="run=${runId}"]`);
  await expect(run).toBeVisible();
  const detailResponse = page.waitForResponse(r => new URL(r.url()).pathname === api + '/history/' + runId);
  await run.click();
  const result = await envelope(await detailResponse);
  expect(result).toMatchObject({record: {id: runId, mode: 'native'}, outcome_count: 12,
    protocol_id: reference.protocol_id, input_ref_id: reference.input_ref_id, source_record_sha256: proof.source_record_sha256,
    summaries: reference.summaries});
  const outcomes = () => page.waitForResponse(r => new URL(r.url()).pathname === api + '/history/' + runId + '/outcomes');
  const first = outcomes();
  await page.getByRole('tab', {name: 'Статистика'}).press('ArrowRight');
  await expect(page.getByRole('tab', {name: /Спостереження/})).toBeFocused();
  const firstPage = await envelope(await first);
  await expect(page.getByText('1–10 з 12')).toBeVisible();
  await page.setViewportSize({width: 1024, height: 900});
  await capture('observations-1024');
  const next = outcomes();
  await page.getByRole('button', {name: 'Наступні спостереження'}).click();
  const secondPage = await envelope(await next);
  await expect(page.getByText('11–12 з 12')).toBeVisible();
  expect([firstPage.offset, secondPage.offset]).toEqual([0, 10]);
  expect(secondPage.artifact_id).toBe(result.record.artifact_id);
  const key = (row: any) => [row.cohort, row.event_time_us, row.horizon_us].join(':');
  const sorted = (rows: any[]) => [...rows].sort((a,b) => key(a).localeCompare(key(b)));
  expect(sorted([...firstPage.rows, ...secondPage.rows])).toEqual(sorted(reference.outcomes));
  await page.getByRole('button', {name: 'Попередні спостереження'}).click();
  await expect(page.getByText('1–10 з 12')).toBeVisible();
  await page.reload();
  await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', runId);
  await page.getByRole('tab', {name: /Спостереження/}).click();
  await expect(page.getByText('1–10 з 12')).toBeVisible();
  expect(mutations).toEqual([api + '/preflight', api + '/jobs']);
});
