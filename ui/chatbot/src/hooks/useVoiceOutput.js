import { useEffect } from 'react';

/** Helper: fetch the spoken version of a text and play it. Errors are only logged. */
async function speak(text) {
  try {
    const res = await fetch("/api/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) {
      console.error("TTS error", await res.text());
      return;
    }

    const url = URL.createObjectURL(await res.blob());
    const audio = new Audio(url);
    audio.onended = () => URL.revokeObjectURL(url);
    audio.play().catch((err) => console.warn("Audio play blocked:", err));
  } catch (err) {
    console.error("TTS fetch fail", err);
  }
}

/**
 * Reads the latest answer aloud once it is complete.
 * @param {boolean} options.enabled
 * @param {object[]} options.messages - The conversation.
 */
export default function useVoiceOutput({ enabled, messages }) {
  const last = messages[messages.length - 1];
  const isComplete = last?.sender === 'bot' && last.status === 'complete';

  useEffect(() => {
    if (enabled && isComplete && last.text.trim() !== '') speak(last.text);
  }, [enabled, isComplete, last?.clientId]);
}
