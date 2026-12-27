import { useState } from "react";

/**
 * Form for adding a text as a new chunk.
 * @param props.onAdd - Saves the text and resolves to whether that worked.
 */
export default function AddChunkForm({ onAdd }: { onAdd: (text: string) => Promise<boolean> }) {
  const [text, setText] = useState("");

  /** Add the text, and clear the form if it was saved. */
  const submit = async () => {
    const trimmed = text.trim();
    if (trimmed && (await onAdd(trimmed))) setText("");
  };

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
      className="flex items-center gap-2 mb-6"
    >
      <input
        className="border border-gray-300 px-3 py-2 rounded w-full focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
        placeholder="Enter new text"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <button
        type="submit"
        disabled={!text.trim()}
        className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 transition-colors disabled:bg-gray-400 disabled:cursor-not-allowed"
      >
        Add
      </button>
    </form>
  );
}
