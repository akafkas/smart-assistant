import { Mic, StopCircle } from 'lucide-react';
import useVoiceInput from '../hooks/useVoiceInput';

/**
 * Button that starts and stops a voice recording.
 * @param {(text: string) => void} props.onTranscript - Receives the recognized text.
 * @param {boolean} props.enabled
 */
export default function MicButton({ onTranscript, enabled }) {
  const { status, start, stop } = useVoiceInput({ onTranscript, enabled });

  /** Start recording, or stop the current one. */
  const handleClick = () =>
    status === "idle" ? start() : stop();

  const base =
    "p-2 rounded-full transition-colors disabled:opacity-40";
  const color =
    status === "recording" ? "bg-red-500 text-white" : "bg-gray-200 text-gray-700";

  return (
    <button
      onClick={handleClick}
      disabled={!enabled}
      className={`${base} ${color}`}
      title={enabled ? "Voice input" : "Voice input disabled"}
    >
      {status === "recording" ? (
        <StopCircle size={18} />
      ) : (
        <Mic size={18} />
      )}
    </button>
  );
}
