import { API_BASE_URL } from '../config';

/** Sends ratings to the backend. */
class FeedbackAPI {
  /** @param {string} baseURL - Address of the backend, without a trailing slash. */
  constructor(baseURL) {
    this.baseURL = baseURL;
    this.sessionToken = null;
  }

  /**
   * Set the token that the backend sends when the chat WebSocket opens. It identifies
   * the conversation whose messages may be rated.
   * @param {string} token
   */
  setSessionToken(token) {
    this.sessionToken = token;
  }

  /**
   * Rate an answer.
   * @param {string} messageId - ID of the stored answer.
   * @param {1|-1} feedbackValue - 1 is positive, -1 is negative.
   * @returns {Promise<object>} The backend's confirmation. Rejects if the rating was not saved.
   */
  async submitMessageFeedback(messageId, feedbackValue) {
    return this.post('/api/feedback/message', {
      message_id: messageId,
      feedback_value: feedbackValue,
    });
  }

  /**
   * Rate one tool call of an answer.
   * @param {string} messageId - ID of the stored answer.
   * @param {string} toolName
   * @param {1|-1} feedbackValue - 1 is positive, -1 is negative.
   * @param {string|null} toolCallId - Needed when the answer used the tool more than once.
   * @returns {Promise<object>} The backend's confirmation. Rejects if the rating was not saved.
   */
  async submitToolFeedback(messageId, toolName, feedbackValue, toolCallId = null) {
    return this.post('/api/feedback/tool', {
      message_id: messageId,
      tool_name: toolName,
      feedback_value: feedbackValue,
      tool_call_id: toolCallId,
      target_type: 'tool',
    });
  }

  /**
   * Helper: send JSON with the session token.
   * @returns {Promise<object>} The parsed response. Rejects with a readable message on any error.
   */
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
