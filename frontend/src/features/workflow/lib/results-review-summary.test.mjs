import test from 'node:test';
import assert from 'node:assert/strict';
import { resultsReviewSummary } from './results-review-summary.ts';

test('current confirmation, stale and unknown stay distinct', () => {
  const review = { questions:[{id:'a',freshness:'CURRENT'}, {id:'b',freshness:'STALE'}, {id:'c',freshness:'UNKNOWN'}, {id:'d',freshness:'CURRENT'}],
    answers:{a:{answer:'CONFIRMED'}, b:{answer:'CONFIRMED'}, c:{answer:'CONFIRMED'}, d:{answer:'UNKNOWN'}} };
  assert.deepEqual(resultsReviewSummary(review), {total:4, confirmed:1, stale:1, unknown:2});
});
test('unanswered current questions stay open', () => {
  assert.deepEqual(resultsReviewSummary({questions:[{id:'x',freshness:'CURRENT'}],answers:{}}), {total:1, confirmed:0, stale:0, unknown:1});
});
