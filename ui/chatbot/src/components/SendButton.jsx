import { Send } from 'lucide-react';

/** Button with a paper plane that sends the message. */
export default function SendButton({ onClick, disabled }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`p-2 rounded-full transition-colors ${
        disabled
          ? 'text-gray-400'
          : 'text-blue-500 hover:bg-blue-50'
      }`}
    >
      <Send size={18} />
    </button>
  );
}
