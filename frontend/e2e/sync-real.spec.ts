import { expect, test } from '@playwright/test';
import { writeFileSync, unlinkSync } from 'node:fs';
import { openChartData } from './menu';

test('real offline mutation: duplicate/lost response, reload retry, cancel and explicit new bounded cycle',async({page})=>{
  test.setTimeout(45000);
  let posts:{key:string;body:string}[]=[],lost=true;
  await page.route('**/api/v2/sync/operations',async route=>{
    if(route.request().method()!=='POST')return route.continue();
    posts.push({key:route.request().headers()['idempotency-key'],body:route.request().postData()!});
    if(lost){lost=false;await route.fetch();return route.abort('connectionreset');}
    return route.continue();
  });
  await openChartData(page,'/?view=data#token='+process.env.LIQVA_E2E_TOKEN);
  const panel=page.getByRole('region',{name:'Оновлення історії'});
  await expect(panel.getByText('Запуск дозволено',{exact:true})).toBeVisible();
  await expect(panel.getByRole('article')).toHaveCount(0);
  await panel.getByRole('button',{name:'Переглянути план'}).click();
  const start=panel.getByRole('button',{name:'Підтвердити й запустити один цикл'});
  await start.evaluate((button:HTMLButtonElement)=>{button.click();button.click();});
  const retry=panel.getByRole('button',{name:'Повторити той самий запит'});
  await expect(retry).toBeVisible();expect(posts).toHaveLength(1);
  await page.reload();await openChartData(page);await expect(retry).toBeEnabled();expect(posts).toHaveLength(1);
  await retry.click();await expect(panel.getByRole('heading',{name:'Оновлення триває'})).toBeVisible();
  expect(posts).toHaveLength(2);expect(posts[1]).toEqual(posts[0]);
  const stored=await page.evaluate(()=>JSON.parse(sessionStorage.getItem('liqva.manual-sync.v1')!));
  const id=stored.operation_id;expect(id).toMatch(/^[0-9a-f-]{36}$/);
  await page.reload();await openChartData(page);await expect(panel.getByRole('heading',{name:'Оновлення триває'})).toBeVisible();expect(posts).toHaveLength(2);
  // Release the actual offline ZIP into the real parser/publication path.
  writeFileSync(process.env.LIQVA_SYNC_RELEASE!,'release');
  await expect(panel.getByRole('heading',{name:'Один цикл завершено'})).toBeVisible();
  await panel.getByText('Звіт, точні значення та причини').click();
  await expect(panel.getByText('Результат циклу: bounded',{exact:false})).toBeVisible();
  await expect(panel.getByText('verified · спроб 0',{exact:false})).toBeVisible();
  await panel.getByRole('button',{name:'Оновити список історичних серій'}).click();expect(posts).toHaveLength(2);
  expect(await page.evaluate(()=>JSON.parse(sessionStorage.getItem('liqva.manual-sync.v1')!).operation_id)).toBe(id);
  // A new explicit key starts the next cycle. Cancel while its real source gate is held.
  unlinkSync(process.env.LIQVA_SYNC_RELEASE!);
  await panel.getByRole('button',{name:'Переглянути план'}).click();
  await start.click();await expect(panel.getByRole('heading',{name:'Оновлення триває'})).toBeVisible();
  expect(posts).toHaveLength(3);expect(posts[2].key).not.toBe(posts[0].key);
  await panel.getByRole('button',{name:'Скасувати оновлення'}).click();
  await expect(panel.getByRole('heading',{name:'Цикл зупинено'})).toBeVisible();
  expect(await page.evaluate(()=>JSON.parse(sessionStorage.getItem('liqva.manual-sync.v1')!).operation_id)).not.toBe(id);
  await panel.getByText('Збережені операції',{exact:true}).click();await panel.getByRole('button',{name:'Прочитати історію'}).click();
  await expect(panel.locator('.sync-history li')).toHaveCount(2);
});
