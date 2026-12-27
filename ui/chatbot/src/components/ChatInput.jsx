import { useRef, useState } from 'react';
import MicButton from './MicButton';
import SendButton from './SendButton';

/**
 * Message box of the conversation, with the microphone and send buttons.
 * @param {(text: string) => void} props.onSend
 * @param {boolean} props.voiceInputEnabled
 */
export default function ChatInput({ onSend, voiceInputEnabled }) {
  const [inputValue, setInputValue] = useState("");
  const inputRef = useRef(null);

  /** Store the text and fit the box to its height. */
  const handleChange = (e) => {
    setInputValue(e.target.value);
    // Adjust height based on content
    e.target.style.height = '30px';
    e.target.style.height = e.target.scrollHeight + 'px';
  };

  /** Send typed or dictated text. Either way, the input is cleared. */
  const send = (text) => {
    onSend(text);
    setInputValue("");
    inputRef.current.style.height = "30px";
  };

  /** Send on Enter. Shift+Enter adds a line, and Enter that ends an IME composition is ignored. */
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (inputValue.trim() !== "") send(inputValue);
    }
  };

  return (
    <div className="p-4">
      <div className="max-w-2xl mx-auto">
        <div className="flex items-end rounded-2xl border border-gray-300 bg-gray-50 px-4 py-3 shadow-sm hover:shadow-md transition-shadow">
          <textarea
            ref={inputRef}
            rows="1"
            value={inputValue}
            onChange={handleChange}
            onKeyDown={handleKeyDown}
            placeholder="Ask anything..."
            className="flex-1 bg-transparent outline-none px-2 py-1.5 placeholder-gray-500 resize-none min-h-[35px] max-h-[200px] overflow-y-auto text-[15px]"
          />
          <div className="flex items-center gap-2 pl-2">
            {/* Mic next to Send */}
            <MicButton
              onTranscript={send}
              enabled={voiceInputEnabled}
            />
            <SendButton
              onClick={() => send(inputValue)}
              disabled={inputValue.trim() === ""}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
