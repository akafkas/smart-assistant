const STYLES = {
  message: {
    size: 16,
    button: 'p-1 hover:bg-gray-100',
    idle: 'text-gray-400',
    positive: 'text-blue-500',
    negative: 'text-red-500',
    labels: ['Thumbs up', 'Thumbs down'],
  },
  tool: {
    size: 14,
    button: 'p-1 hover:bg-gray-100',
    idle: 'text-gray-400',
    positive: 'text-blue-500',
    negative: 'text-red-500',
    labels: ['Helpful tool', 'Unhelpful tool'],
  },
};

/** Message shown when a rating could not be saved. Renders nothing without a text. */
export function FeedbackError({ text }) {
  return text && <span role="alert" className="text-xs text-red-500">{text}</span>;
}

/**
 * Thumbs up and thumbs down.
 * @param {1|-1|null} props.rating - The current rating.
 * @param {(rating: 1|-1) => void} props.onRate
 * @param {boolean} props.disabled
 * @param {'message'|'tool'} props.variant - Size and labels, for an answer or a tool step.
 */
export default function FeedbackButtons({ rating, onRate, disabled = false, variant = 'message' }) {
  const style = STYLES[variant];

  /** Helper: one of the two buttons. children is the path of its icon. */
  const button = (value, label, selectedColor, children) => (
    <button
      type="button"
      onClick={() => onRate(value)}
      disabled={disabled}
      aria-label={label}
      aria-pressed={rating === value}
      title={label}
      className={`rounded-full transition-colors disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-500 ${style.button} ${
        rating === value ? selectedColor : style.idle
      }`}
    >
      <svg width={style.size} height={style.size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        {children}
      </svg>
    </button>
  );

  return (
    <>
      {button(1, style.labels[0], style.positive,
        <path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3zM7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"></path>
      )}
      {button(-1, style.labels[1], style.negative,
        <path d="M10 15v4a3 3 0 0 1-3 3l-4-9V2h11.28a2 2 0 0 1 2 1.7l1.38 9a2 2 0 0 1-2 2.3zM7 22h3"></path>
      )}
    </>
  );
}
