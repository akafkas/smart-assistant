import { memo } from 'react';
import { User, Bot } from 'lucide-react';
import useFeedback from '../hooks/useFeedback';
import useRevealedText from '../hooks/useRevealedText';
import { answerPhase } from '../utils/chatReducer';
import { completeMarkdown } from '../utils/streamingText';
import AnswerText from './AnswerText';
import CopyButton from './CopyButton';
import DraftingIndicator from './DraftingIndicator';
import FeedbackButtons, { FeedbackError } from './FeedbackButtons';
import ToolStatus from './ToolStatus';
import TypingIndicator from './TypingIndicator';

/** Helper: the bubble of a question. */
function UserMessage({ text }) {
  return (
    <div className="flex justify-end mb-4 group">
      <div className="max-w-[80%] rounded-2xl p-3.5 bg-blue-500 text-white rounded-tr-xl">
        <div className="flex items-center gap-2 mb-1">
          <User size={16} className="text-gray-400 shrink-0" />
          <span className="text-xs opacity-75 truncate">You</span>
        </div>
        <p className="text-sm whitespace-pre-wrap break-words">{text}</p>
      </div>
    </div>
  );
}

/**
 * Helper: one bubble from the first typing dots to the finished answer, with its
 * tool steps, text, error, and buttons.
 * @param {object} props.message - An answer from chatReducer.
 */
function Answer({ message }) {
  const { getFeedback, rateAnswer, rateToolCall } = useFeedback();
  const { tools, text, textStart, error, messageId } = message;
  const revealedText = useRevealedText(text);
  const phase = answerPhase(message);

  const isPartial = phase !== 'done' || revealedText.length < text.length;
  const visibleText = isPartial ? completeMarkdown(revealedText) : text;
  // The indicator stays until there is a new word to show in its place
  const isStarting = isPartial && text.length > textStart &&
    (visibleText.trim() === '' || revealedText.trimEnd().length <= textStart);
  const isWaiting = phase === 'waiting' || (isStarting && tools.length === 0);
  const isDrafting = phase === 'drafting' || (isStarting && phase !== 'tool' && tools.length > 0);

  const hasActions = !isPartial && text !== '';
  const feedback = getFeedback(messageId);
  const areActionsVisible = feedback.rating !== null || feedback.error;

  return (
    <div className="flex justify-start mb-4 group">
      <div className="flex flex-col items-start min-w-0 max-w-[80%]">
        <div className="max-w-full rounded-2xl p-3.5 bg-white border border-gray-200 rounded-tl-xl">
          <div className="flex items-center gap-2 mb-1">
            <Bot size={16} className="text-blue-500 shrink-0" />
            <span className="text-xs opacity-75 truncate">Smart Assistant</span>
          </div>
          {tools.map((tool) => (
            <ToolStatus
              key={tool.toolCallId}
              tool={tool}
              canRate={messageId !== null}
              feedback={getFeedback(tool.toolCallId)}
              onRate={(rating) => rateToolCall(messageId, tool, rating)}
            />
          ))}
          {visibleText.trim() !== '' && (
            <div className={tools.length > 0 ? 'mt-2' : ''}>
              <AnswerText text={visibleText} />
            </div>
          )}
          {isWaiting && <TypingIndicator />}
          {isDrafting && <DraftingIndicator />}
          {error && <p className={`text-sm break-words ${text ? 'mt-2.5' : ''}`}>⚠️ {error}</p>}
        </div>

        {/* Always takes up its space, so that nothing moves when it appears */}
        <div className={`flex gap-1.5 mt-1 h-6 items-center transition-opacity duration-200 ease-out group-hover:opacity-100 focus-within:opacity-100 touch:opacity-100 ${areActionsVisible ? 'opacity-100' : 'opacity-0'}`}>
          {hasActions && (
            <>
              <CopyButton text={text} />
              <FeedbackButtons
                rating={feedback.rating}
                onRate={(rating) => rateAnswer(messageId, rating)}
                disabled={!messageId || feedback.pending}
              />
              <FeedbackError text={feedback.error} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * One entry of the conversation: a question or an answer.
 * Memoized: while one answer is being written, the others don't change.
 */
export default memo(function ChatMessage({ message }) {
  return message.sender === 'user'
    ? <UserMessage text={message.text} />
    : <Answer message={message} />;
});
