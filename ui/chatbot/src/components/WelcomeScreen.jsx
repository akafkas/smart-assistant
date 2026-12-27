import { useState } from 'react';
import { Bot, Search } from 'lucide-react';
import { motion } from 'framer-motion';
import MicButton from './MicButton';
import SendButton from './SendButton';

// Shown when the question contains the key
const TRIGGER_SUGGESTIONS = {
  'document': [
    'What documents are available?',
    'Summarize the uploaded documents.',
    'Which document discusses this topic?'
  ],
  'hello': [
    'Have you seen any good movies or shows recently?',
    'What interesting things have you been up to lately?',
    "What's the last book you read that you enjoyed?",
    "What's a question you've always wanted to ask me?"
  ]
};

/** Helper: the suggested questions for what has been typed so far. */
const suggestionsFor = (input) =>
  Object.entries(TRIGGER_SUGGESTIONS)
    .filter(([trigger]) => input.toLowerCase().includes(trigger))
    .flatMap(([, suggestions]) => suggestions);

/**
 * Start screen with the first question and suggestions for it.
 * @param {(text: string) => void} props.onSend
 * @param {boolean} props.voiceInputEnabled
 */
export default function WelcomeScreen({ onSend, voiceInputEnabled }) {
  const [inputValue, setInputValue] = useState("");
  const [suggestions, setSuggestions] = useState([]);
  const [selectedSuggestionIndex, setSelectedSuggestionIndex] = useState(-1);

  /** Store the text and look up its suggestions. */
  const handleInputChange = (e) => {
    const value = e.target.value;
    setInputValue(value);
    setSuggestions(suggestionsFor(value));
    setSelectedSuggestionIndex(-1);
  };

  /** Send dictated text and clear the input. */
  const handleTranscript = (text) => {
    onSend(text);
    setInputValue("");
  };

  /** Enter sends the selected suggestion or the text, arrow keys select, Escape closes the list. */
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      onSend(suggestions[selectedSuggestionIndex] ?? inputValue);
    } else if (suggestions.length === 0) {
      return;
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedSuggestionIndex(prev =>
        prev < suggestions.length - 1 ? prev + 1 : prev
      );
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedSuggestionIndex(prev => prev > 0 ? prev - 1 : -1);
    } else if (e.key === 'Escape') {
      setSuggestions([]);
      setSelectedSuggestionIndex(-1);
    }
  };

  return (
    <div className="flex flex-col h-screen bg-white">
      <div className="flex-1 flex flex-col items-center justify-center px-4">
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, ease: "easeOut" }}
          className="flex flex-col items-center mb-6"
        >
          <motion.div
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            transition={{ delay: 0.3, duration: 0.5, ease: "easeOut" }}
            className="p-5 rounded-full bg-blue-100 mb-5"
          >
            <Bot size={48} className="text-blue-600" />
          </motion.div>
          <motion.h1
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.5, duration: 0.5 }}
            className="text-4xl font-semibold text-gray-800"
          >
            What can I help with?
          </motion.h1>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.9, duration: 0.6, ease: "easeOut" }}
          className="relative w-full max-w-lg"
        >
          <div className="rounded-full border border-gray-300 bg-gray-50 px-4 py-3 flex items-center shadow-sm">
            <input
              type="text"
              value={inputValue}
              onChange={handleInputChange}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything about my db..."
              className="flex-1 bg-transparent outline-none px-2"
            />
            {/* Mic next to Send */}
            <MicButton
              onTranscript={handleTranscript}
              enabled={voiceInputEnabled}
            />
            <SendButton
              onClick={() => onSend(inputValue)}
              disabled={inputValue.trim() === ""}
            />
          </div>

          {/* Suggestions Dropdown */}
          {suggestions.length > 0 && (
            <div className="absolute w-full mt-2 bg-white rounded-lg border border-gray-200 shadow-lg overflow-hidden">
              {suggestions.map((suggestion, index) => (
                <button
                  key={index}
                  onClick={() => onSend(suggestion)}
                  className={`w-full px-4 py-2 text-left hover:bg-gray-50 ${
                    index === selectedSuggestionIndex ? 'bg-gray-100' : ''
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <Search size={14} className="text-gray-400" />
                    <span>{suggestion}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </motion.div>
      </div>
    </div>
  );
}
