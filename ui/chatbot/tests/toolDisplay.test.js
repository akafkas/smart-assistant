import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { toolDisplay } from '../src/utils/toolDisplay.js';

const STATUSES = ['running', 'completed', 'failed', 'cancelled'];
const label = (name, status, query = null) => toolDisplay({ name, status, query }).label;

test('every tool of the agent has its own labels', () => {
  const agent = readFileSync(
    new URL('../../../src/vector_backend/agent/agent.py', import.meta.url), 'utf8');
  const names = [...agent.matchAll(/@function_tool.*\ndef (\w+)/g)].map((match) => match[1]);
  assert.ok(names.length >= 2);
  for (const name of names) {
    for (const status of STATUSES) {
      assert.notEqual(label(name, status), label('unknown', status), `${name} ${status}`);
      assert.doesNotMatch(label(name, status), new RegExp(name));
    }
  }
});

test('unknown tools get a general label and never show their name', () => {
  for (const name of ['internal_tool', 'constructor']) {
    assert.deepEqual(STATUSES.map((status) => label(name, status)), [
      'Working on your request', 'Completed', 'Something went wrong', 'Stopped']);
  }
});

test('searches show what they look for, shortened', () => {
  assert.equal(label('document_search', 'running', 'annual report'), 'Searching for “annual report”');
  assert.equal(label('document_search', 'running'), 'Searching your documents');
  assert.ok(label('document_search', 'running', 'x'.repeat(500)).length < 110);
  assert.match(label('document_search', 'running', 'word '.repeat(50)), / word…”$/);
});
