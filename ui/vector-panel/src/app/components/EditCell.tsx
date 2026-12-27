import { useState } from "react";

type Props = {
  initialText: string;
  onSave: (text: string) => void;
  onCancel: () => void;
};

/**
 * Input that replaces a chunk's text while it is edited.
 * @param props.onSave - Receives the trimmed text. Disabled while it is empty or unchanged.
 */
export default function EditCell({ initialText, onSave, onCancel }: Props) {
  const [text, setText] = useState(initialText);
  const trimmed = text.trim();

  return (
    <div className="flex items-center space-x-2">
      <input
        className="border border-gray-300 px-2 py-1 rounded w-full focus:outline-none focus:ring-2 focus:ring-blue-500"
        value={text}
        onChange={(e) => setText(e.target.value)}
        autoFocus
      />
      <button
        onClick={() => onSave(trimmed)}
        disabled={!trimmed || trimmed === initialText}
        className="bg-green-600 text-white p-1 rounded hover:bg-green-700 transition-colors disabled:bg-gray-400 disabled:cursor-not-allowed"
        title="Save"
      >
        ✓
      </button>
      <button
        onClick={onCancel}
        className="bg-gray-500 text-white p-1 rounded hover:bg-gray-600 transition-colors"
        title="Cancel"
      >
        ✕
      </button>
    </div>
  );
}
