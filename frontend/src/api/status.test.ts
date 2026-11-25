import { expect, test } from 'vitest';
import { healthLabel } from './status';

test('health response requires explicit ok', () => {
  expect(healthLabel({ status: 'ok' })).toBe('Локальний сервер працює');
  for (const value of [null, {}, 0, { status: 'failed' }]) {
    expect(healthLabel(value)).toBe('Некоректна відповідь сервера');
  }
});
