import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { returnAxis, ReturnTrack } from './ReturnTrack';

it('uses interval limits on the shared axis and draws a solid whisker with sufficient evidence', () => {
  const mean = '0.010000000000';
  const low = '-0.030000000000';
  const high = '0.040000000000';
  const edge = returnAxis([mean, low, high]);
  expect(edge).toBe(40_000_000_000n);
  const markup = renderToStaticMarkup(createElement(ReturnTrack, {
    edge, cohort: 'event', mean, interval: {low, high, insufficient: false},
  }));
  expect(markup).toContain('research-whisker');
  expect(markup).toContain('left:12.5%;width:87.5%');
  expect(markup).not.toContain('insufficient');
});
