import { API_BASE_URL } from '../config';

class FeedbackAPI {
  constructor(baseURL) {
    this.baseURL = baseURL;
    this.sessionToken = null;
  }

  // The backend sends this token when the chat WebSocket opens. It identifies
  // the conversation whose messages may be rated.
  setSessionToken(token) {
    this.sessionToken = token;
  }

  async submitMessageFeedback(messageId, feedbackValue) {
    return this.post('/api/feedback/message', {
      message_id: messageId,
      feedback_value: feedbackValue,
    });
  }

  async submitToolFeedback(messageId, toolName, feedbackValue, toolCallId = null) {
    return this.post('/api/feedback/tool', {
      message_id: messageId,
      tool_name: toolName,
      feedback_value: feedbackValue,
      tool_call_id: toolCallId,
      target_type: 'tool',
    });
  }

  async post(path, body) {
    const headers = { 'Content-Type': 'application/json' };
    if (this.sessionToken) headers['X-Session-Token'] = this.sessionToken;

    // fetch itself rejects on network errors
    const res = await fetch(`${this.baseURL}${path}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const { detail } = await res.json().catch(() => ({}));
      // Validation errors (422) return a list of problems instead of a string.
      throw new Error(typeof detail === 'string' ? detail : `Request failed (${res.status})`);
    }
    return res.json();
  }
}

export const feedbackAPI = new FeedbackAPI(API_BASE_URL);
