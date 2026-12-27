import { useRef, useState } from 'react';
import { feedbackAPI } from '../api/feedback';

const NOT_RATED = { rating: null, pending: false, error: null };

// Ratings (1, -1 or null) of one answer and its tool calls, keyed by their backend UUIDs.
export default function useFeedback() {
  const [feedback, setFeedback] = useState({});
  const pendingRef = useRef(new Set());              // blocks double clicks before re-render

  const getFeedback = (targetId) => feedback[targetId] ?? NOT_RATED;

  const update = (targetId, changes) =>
    setFeedback(prev => ({ ...prev, [targetId]: { ...NOT_RATED, ...prev[targetId], ...changes } }));

  // Show the rating immediately, and restore the previous one if saving fails.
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

  const rateAnswer = (messageId, rating) =>
    submitRating(messageId, rating, () => feedbackAPI.submitMessageFeedback(messageId, rating));

  const rateToolCall = (messageId, { toolCallId, name }, rating) =>
    submitRating(toolCallId, rating, () =>
      feedbackAPI.submitToolFeedback(messageId, name, rating, toolCallId));

  return { getFeedback, rateAnswer, rateToolCall };
}
