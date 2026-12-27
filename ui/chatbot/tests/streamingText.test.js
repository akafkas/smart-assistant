import assert from 'node:assert/strict';
import { test } from 'node:test';
import { completeMarkdown, nextLength, REVEAL_INTERVAL_MS } from '../src/utils/streamingText.js';

function revealSteps(text) {
  const steps = [];
  for (let shown = 0; shown < text.length;) {
    const next = nextLength(text, shown);
    assert.ok(next > shown, 'always moves forward');
    steps.push(text.slice(shown, next));
    shown = next;
  }
  return steps;
}

test('text appears in whole words and nothing is lost', () => {
  const text = 'Γειά σου!  Two spaces,\n\n- a list\n- of things\t and more words to come.\n';
  const steps = revealSteps(text);
  assert.equal(steps.join(''), text);
  assert.ok(steps.length > 5);
  for (const step of steps.slice(0, -1)) assert.match(step, /\s$/);
});

test('long answers finish in about a second and a half', () => {
  const steps = revealSteps('word '.repeat(1000));
  assert.ok(steps.length * REVEAL_INTERVAL_MS < 1800, `${steps.length} steps`);
  assert.ok(steps[0].length > steps.at(-1).length);
});

test('very long words are cut without breaking an emoji', () => {
  const steps = revealSteps('😀'.repeat(200));
  assert.ok(steps.length > 5);
  for (const step of steps) assert.ok(step.isWellFormed());
});

test('half-written Markdown is closed or held back', () => {
  for (const [partial, shown] of [
    ['Some **bold te', 'Some **bold te**'],
    ['Some **', 'Some '],
    ['Some **bold** text', 'Some **bold** text'],
    ['Run `npm ', 'Run `npm`'],
    ['Intro:\n-', 'Intro:\n'],
    ['Intro:\n- ', 'Intro:\n'],
    ['Intro:\n- a', 'Intro:\n- a'],
    ['One.\n\n##', 'One.\n\n'],
    ['1. one\n2.', '1. one\n'],
    ['**done**\n\nThen **mo', '**done**\n\nThen **mo**'],
    ['```py\na = "**"\n#', '```py\na = "**"\n#'],
    ['2 - 1 = 1', '2 - 1 = 1'],
    ['See [the report](https://example.com/a/lo', 'See the report'],
    ['See [the report](https://example.com)', 'See [the report](https://example.com)'],
    ['An array[0] (and', 'An array[0] (and'],
  ]) {
    assert.equal(completeMarkdown(partial), shown, JSON.stringify(partial));
  }
});
