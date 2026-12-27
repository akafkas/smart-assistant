import { Send } from 'lucide-react';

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
