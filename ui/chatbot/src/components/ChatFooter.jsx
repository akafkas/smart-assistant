import { useEffect, useRef, useState } from 'react';

/** Helper: one checkbox of the options menu. */
function VoiceToggle({ label, checked, onChange }) {
  return (
    <label className="flex items-center px-4 py-2 text-sm text-gray-700 hover:bg-gray-100 gap-2 cursor-pointer">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{label}</span>
    </label>
  );
}

/** Footer with the credit line and the menu for voice input and output. */
export default function ChatFooter({
  voiceInputEnabled,
  setVoiceInputEnabled,
  voiceOutputEnabled,
  setVoiceOutputEnabled,
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef(null);

  useEffect(() => {
    /** Close the menu on a click anywhere else. */
    const handleClickOutside = (event) => {
      if (menuOpen && menuRef.current && !menuRef.current.contains(event.target)) {
        setMenuOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [menuOpen]);

  return (
    <div className="p-2 bg-white flex justify-center items-center gap-3 border-t border-gray-100">
      <div className="text-sm text-gray-500">
        Developed by akafkas
      </div>
      <div className="relative" ref={menuRef}>
        <button
          onClick={() => setMenuOpen(!menuOpen)}
          className="p-2 rounded-full hover:bg-gray-100"
          title="More options"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-gray-500">
            <circle cx="12" cy="12" r="1"></circle>
            <circle cx="19" cy="12" r="1"></circle>
            <circle cx="5" cy="12" r="1"></circle>
          </svg>
        </button>
        {menuOpen && (
          <div className="absolute bottom-full right-0 mb-2 w-48 bg-white rounded-lg shadow-lg border border-gray-200">
            <VoiceToggle label="Voice input" checked={voiceInputEnabled} onChange={setVoiceInputEnabled} />
            <VoiceToggle label="Voice output" checked={voiceOutputEnabled} onChange={setVoiceOutputEnabled} />
          </div>
        )}
      </div>
    </div>
  );
}
