import { expect, it } from 'vitest';

const sources = import.meta.glob(['../**/*.ts', '../**/*.tsx', '!../**/*.test.ts'], {query: '?raw', import: 'default', eager: true}) as Record<string, string>;

/** The screen speaks of setups, checks and runs. Names in the code are English, so any such word is a text for the user. */
it('no text for the user says the old word or names an old section', () => {
  expect(Object.keys(sources).length).toBeGreaterThan(50);
  const found = Object.entries(sources).flatMap(([file, text]) => text.split('\n').flatMap((line, i) => /[Гг]іпотез|«Дослідження»|Дослідження \//.test(line) ? [`${file}:${i + 1}`] : []));
  expect(found).toEqual([]);
});
