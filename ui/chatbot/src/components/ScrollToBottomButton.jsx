import { ArrowDown } from 'lucide-react';

/**
 * Arrow button above the message box, shown while the user reads earlier messages.
 * @param {boolean} props.isVisible
 * @param {boolean} props.hasNewContent - Adds a dot for messages that arrived meanwhile.
 * @param {() => void} props.onClick
 */
export default function ScrollToBottomButton({ isVisible, hasNewContent, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={!isVisible}
      aria-hidden={!isVisible}
      aria-label={hasNewContent ? 'Scroll to the latest message (new content)' : 'Scroll to the latest message'}
      className={`absolute bottom-3 left-1/2 -translate-x-1/2 p-2 rounded-full bg-white border border-gray-200 shadow-sm text-gray-500 hover:text-gray-700 hover:bg-gray-50 transition duration-200 ease-out motion-reduce:transition-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-500 ${
        isVisible ? 'opacity-100' : 'opacity-0 translate-y-1 pointer-events-none'
      }`}
    >
      <ArrowDown size={16} aria-hidden="true" />
      {hasNewContent && (
        <span className="absolute top-0 right-0 w-2 h-2 rounded-full bg-blue-500" />
      )}
    </button>
  );
}
