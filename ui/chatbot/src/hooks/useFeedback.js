import { useRef, useState } from 'react';
import { feedbackAPI } from '../api/feedback';

const NOT_RATED = { rating: null, pending: false, error: null };

/**
 * Holds the ratings (1, -1 or null) of one answer and its tool calls, keyed by their
 * backend UUIDs.
 * @returns {object} getFeedback(), rateAnswer(), and rateToolCall().
 */
export default function useFeedback() {
  const [feedback, setFeedback] = useState({});
  const pendingRef = useRef(new Set());              // blocks double clicks before re-render

  /** Return the rating of an answer or tool call, whether it is being saved, and its error. */
  const getFeedback = (targetId) => feedback[targetId] ?? NOT_RATED;

  /** Helper: change some fields of one rating. */
  const update = (targetId, changes) =>
    setFeedback(prev => ({ ...prev, [targetId]: { ...NOT_RATED, ...prev[targetId], ...changes } }));

  /**
   * Helper: show the rating immediately, and restore the previous one if saving fails.
   * @param {string} targetId - ID of the answer or tool call.
   * @param {1|-1} rating
   * @param {() => Promise} send - Saves the rating.
   */
  const submitRating = async (targetId, rating, send) => {
    const previous = getFeedback(targetId).rating;
    if (pendingRef.current.has(targetId) || previous === rating) return;

    pendingRef.current.add(targetId);
    update(targetId, { rating, pending: true, error: null });
    try {
      await send();
      update(targetId, { pending: false });
    } catch (err) {
      console.error('Failed to save feedback: ', err);
      update(targetId, {
        rating: previous,
        pending: false,
        error: 'Rating not saved. Please try again.',
      });
    } finally {
      pendingRef.current.delete(targetId);
    }
  };

  /** Rate the answer with this backend ID. */
  const rateAnswer = (messageId, rating) =>
    submitRating(messageId, rating, () => feedbackAPI.submitMessageFeedback(messageId, rating));

  /** Rate one tool call of the answer with this backend ID. */
  const rateToolCall = (messageId, { toolCallId, name }, rating) =>
    submitRating(toolCallId, rating, () =>
      feedbackAPI.submitToolFeedback(messageId, name, rating, toolCallId));

  return { getFeedback, rateAnswer, rateToolCall };
}
