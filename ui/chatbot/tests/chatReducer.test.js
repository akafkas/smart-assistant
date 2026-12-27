import assert from 'node:assert/strict';
import { test } from 'node:test';
import { answerPhase, chatReducer } from '../src/utils/chatReducer.js';

const ask = (messages, n, isConnected = true) => chatReducer(messages, {
  type: 'asked', text: `question ${n}`, questionId: `q${n}`, answerId: `a${n}`, isConnected });

const receive = (messages, ...events) =>
  events.reduce((state, event) => chatReducer(state, { type: 'received', event }), messages);

const running = (response_id, id, name = 'document_search') =>
  ({ type: 'tool_running', response_id, tool_call_id: id, name, query: 'x' });
const complete = (response_id, id) =>
  ({ type: 'tool_complete', response_id, tool_call_id: id, name: 'document_search' });
const token = (response_id, text) => ({ token: text, response_id });
const eos = (response_id) => ({ event: 'EOS', response_id });
const statuses = (answer) => answer.tools.map((tool) => `${tool.toolCallId}:${tool.status}`);

test('phases of an answer that uses tools', () => {
  let messages = ask([], 1);
  const phases = [answerPhase(messages[1])];
  for (const event of [
    running('r', 't1'), running('r', 't2'), complete('r', 't1'), complete('r', 't2'),
    token('r', 'Hi'), { type: 'message_id', response_id: 'r', message_id: 'm' }, eos('r'),
  ]) {
    messages = receive(messages, event);
    phases.push(answerPhase(messages[1]));
  }
  assert.deepEqual(phases, [
    'waiting', 'tool', 'tool', 'tool', 'drafting', 'answering', 'answering', 'done']);
});

test('the answer keeps one entry and one key throughout', () => {
  const messages = receive(ask([], 1), running('r', 't'), complete('r', 't'),
    token('r', 'Γειά \n'), token('r', ' σου'),
    { type: 'message_id', response_id: 'r', message_id: 'm' }, eos('r'));
  assert.equal(messages.length, 2);
  const { clientId, messageId, text, status } = messages[1];
  assert.deepEqual({ clientId, messageId, text, status },
    { clientId: 'a1', messageId: 'm', text: 'Γειά \n σου', status: 'complete' });
});

test('calls of the same tool finish independently', () => {
  let messages = receive(ask([], 1), running('r', 't1'), running('r', 't2'), complete('r', 't2'));
  assert.deepEqual(statuses(messages[1]), ['t1:running', 't2:completed']);
  messages = receive(messages, { type: 'tool_error', response_id: 'r', tool_call_id: 't1' });
  assert.deepEqual(statuses(messages[1]), ['t1:failed', 't2:completed']);
  assert.equal(answerPhase(messages[1]), 'drafting');
});

test('text written before a tool call does not hide what follows', () => {
  let messages = receive(ask([], 1), token('r', 'Let me check.'), running('r', 't'));
  assert.equal(answerPhase(messages[1]), 'tool');
  messages = receive(messages, complete('r', 't'));
  assert.equal(answerPhase(messages[1]), 'drafting');
  messages = receive(messages, token('r', '\n\nFound.'));
  assert.equal(answerPhase(messages[1]), 'answering');
});

test('two questions in a row get their own answers', () => {
  const messages = receive(ask(ask([], 1), 2),
    token('r1', 'one'), eos('r1'), token('r2', 'two'),
    { type: 'message_id', response_id: 'r2', message_id: 'm2' }, eos('r2'));
  assert.deepEqual(messages.map((m) => m.text), ['question 1', 'one', 'question 2', 'two']);
  assert.deepEqual([messages[1].messageId, messages[3].messageId], [null, 'm2']);
});

test('unrelated messages keep their identity, so they are not rendered again', () => {
  const before = receive(ask(receive(ask([], 1), token('r1', 'one'), eos('r1')), 2), token('r2', 'a'));
  const after = receive(before, token('r2', 'b'));
  assert.deepEqual(after.map((m, i) => m === before[i]), [true, true, true, false]);
});

test('an error ends the answer and stops running tools', () => {
  const messages = receive(ask([], 1), complete('r', 'x'), running('r', 't1'), complete('r', 't1'),
    running('r', 't2'), { error: 'Failed', response_id: 'r' });
  assert.deepEqual(statuses(messages[1]), ['t1:completed', 't2:cancelled']);
  assert.equal(messages[1].error, 'Failed');
  assert.equal(answerPhase(messages[1]), 'done');
  // Events that arrive afterwards change nothing
  assert.equal(receive(messages, token('r', 'late'), eos('r')), messages);
});

test('an error of the whole connection has no response_id', () => {
  const messages = receive(ask([], 1), token('r', 'half'), { error: 'Failed' });
  assert.deepEqual([messages[1].text, messages[1].error], ['half', 'Failed']);
});

test('losing the connection ends every open answer and no finished one', () => {
  const open = ask(receive(ask([], 1), token('r', 'done'), eos('r')), 2);
  const messages = chatReducer(open, { type: 'disconnected' });
  assert.equal(messages[1], open[1]);
  assert.match(messages[3].error, /connection was lost/);
  assert.equal(chatReducer(messages, { type: 'disconnected' }), messages);
});

test('asking without a connection fails at once', () => {
  const [, answer] = ask([], 1, false);
  assert.match(answer.error, /Unable to reach/);
  assert.equal(answerPhase(answer), 'done');
});

test('events without an open answer are ignored', () => {
  assert.deepEqual(receive([], token('r', 'x'), eos('r')), []);
});
