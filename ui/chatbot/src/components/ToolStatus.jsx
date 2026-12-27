import { Ban, Check, CircleAlert } from 'lucide-react';
import { toolDisplay } from '../utils/toolDisplay';
import FeedbackButtons, { FeedbackError } from './FeedbackButtons';
import StatusLine from './StatusLine';

const FINISHED_ICONS = { completed: Check, failed: CircleAlert, cancelled: Ban };

/**
 * The status line of one tool call, from running to finished.
 * @param {object} props.tool - A tool call from chatReducer.
 * @param {boolean} props.canRate - The answer is stored, so its tool calls can be rated.
 * @param {object} props.feedback - The current rating, from useFeedback.
 * @param {(rating: 1|-1) => void} props.onRate
 */
export default function ToolStatus({ tool, canRate, feedback, onRate }) {
  const { icon, motion, label } = toolDisplay(tool);
  const isRated = feedback.rating !== null || feedback.error;

  return (
    <StatusLine
      icon={FINISHED_ICONS[tool.status] ?? icon}
      label={label}
      isRunning={tool.status === 'running'}
      motion={motion}
    >
      {tool.status === 'completed' && canRate && (
        <span className={`flex items-center gap-0.5 -my-0.5 transition-opacity duration-200 ease-out group-hover/status:opacity-100 focus-within:opacity-100 touch:opacity-100 ${isRated ? 'opacity-100' : 'opacity-0'}`}>
          <FeedbackButtons
            variant="tool"
            rating={feedback.rating}
            onRate={onRate}
            disabled={feedback.pending}
          />
          <FeedbackError text={feedback.error} />
        </span>
      )}
    </StatusLine>
  );
}
