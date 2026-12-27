// Turns WebSocket events into the list of messages. One question produces a
// user message and one answer; the answer holds its tool calls and its text.

/** Helper: whether a message is an answer that is still being worked on. */
const isActive = (message) => message.sender === 'bot' && message.status === 'active';

/** Helper: the empty answer that is added together with a question. */
const newAnswer = (clientId) => ({
  clientId,              // React key: exists before the backend's IDs and never changes
  sender: 'bot',
  responseId: null,      // links the events of this answer
  messageId: null,       // ID of the stored answer, needed for rating it
  status: 'active',      // active, complete or failed
  tools: [],
  text: '',
  textStart: 0,          // length of the text when the last tool call started
  error: null,
});

/** Helper: change the status of the tool call with this ID, and of no other. */
const setToolStatus = (tools, toolCallId, status) =>
  tools.map((tool) => (tool.toolCallId === toolCallId ? { ...tool, status } : tool));

/** Helper: end an answer with an error and mark its running tools as cancelled. */
const fail = (answer, error) => ({
  ...answer,
  status: 'failed',
  error,
  tools: answer.tools.map((tool) =>
    tool.status === 'running' ? { ...tool, status: 'cancelled' } : tool),
});

/** Helper: apply one WebSocket event to the answer it belongs to. */
function updateAnswer(answer, event) {
  if (event.type === 'tool_running') {
    const tool = {
      toolCallId: event.tool_call_id,
      name: event.name,
      query: event.query ?? null,
      status: 'running',
    };
    return { ...answer, tools: [...answer.tools, tool], textStart: answer.text.length };
  }
  if (event.type === 'tool_complete' || event.type === 'tool_error') {
    const status = event.type === 'tool_complete' ? 'completed' : 'failed';
    return { ...answer, tools: setToolStatus(answer.tools, event.tool_call_id, status) };
  }
  if (event.type === 'message_id') return { ...answer, messageId: event.message_id };
  if (event.token) return { ...answer, text: answer.text + event.token };
  if (event.error) return fail(answer, event.error);
  if (event.event === 'EOS') return { ...answer, status: 'complete' };
  return answer;
}

/**
 * Helper: the answer an event belongs to. The first event of an answer brings its
 * response_id; the backend answers questions in the order they were asked.
 */
function findAnswer(messages, responseId) {
  const known = responseId && messages.find((m) => m.responseId === responseId);
  return known || messages.find((m) => isActive(m) && (!responseId || !m.responseId));
}

/**
 * Reducer for the conversation. It never changes its input, and messages that an
 * action does not affect stay the same objects.
 * @param {object[]} messages
 * @param {object} action - type 'asked' (a new question), 'received' (a WebSocket event)
 * or 'disconnected'.
 * @returns {object[]} The new messages.
 */
export function chatReducer(messages, action) {
  switch (action.type) {
    case 'asked': {
      const answer = newAnswer(action.answerId);
      return [
        ...messages,
        { clientId: action.questionId, sender: 'user', text: action.text },
        action.isConnected ? answer : fail(answer, 'Unable to reach the assistant right now.'),
      ];
    }
    case 'received': {
      const { event } = action;
      const answer = findAnswer(messages, event.response_id);
      if (!answer || !isActive(answer)) return messages;
      const updated = {
        ...updateAnswer(answer, event),
        responseId: event.response_id ?? answer.responseId,
      };
      return messages.map((m) => (m === answer ? updated : m));
    }
    case 'disconnected':
      return messages.some(isActive)
        ? messages.map((m) =>
            isActive(m) ? fail(m, 'The connection was lost. Reload the page to continue.') : m)
        : messages;
    default:
      return messages;
  }
}

/**
 * What the assistant is doing right now.
 * @param {object} answer
 * @returns {'waiting'|'tool'|'drafting'|'answering'|'done'}
 */
export function answerPhase({ status, tools, text, textStart }) {
  if (status !== 'active') return 'done';
  if (tools.some((tool) => tool.status === 'running')) return 'tool';
  if (text.length > textStart) return 'answering';
  return tools.length > 0 ? 'drafting' : 'waiting';
}
