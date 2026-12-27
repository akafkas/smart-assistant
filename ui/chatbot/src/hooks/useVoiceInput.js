import { useState, useRef, useCallback } from "react";

const MAX_DURATION_MS = 30000;
const CHUNK_INTERVAL_MS = 200;
const MIN_AUDIO_BYTES = 100;
const MIME_TYPES = ['audio/webm', 'audio/mp4', 'audio/ogg'];

/**
 * Helper: turn a recording into text with the backend.
 * @returns {Promise<string>} The text. Rejects if the transcription failed.
 */
async function transcribe(blob, mimeType) {
  const formData = new FormData();
  formData.append("audio", blob, `speech.${mimeType.split('/')[1]}`);
  const response = await fetch("/api/transcribe", { method: "POST", body: formData });
  if (!response.ok) {
    throw new Error(`Transcription failed: ${await response.text()}`);
  }
  const { transcript } = await response.json();
  return transcript.trim();
}

/** Helper: stop a recorder after collecting its last piece of audio. Does nothing if it is idle. */
function stopRecorder(recorder) {
  if (recorder?.state !== "recording") return;
  // Ask for the last chunk, and leave time for it to arrive before stopping
  recorder.requestData();
  setTimeout(() => {
    if (recorder.state === "recording") recorder.stop();
  }, 100);
}

/**
 * Records from the microphone and transcribes the recording.
 * @param {(text: string) => void} options.onTranscript - Receives the text.
 * @param {boolean} options.enabled
 * @returns {object} status (idle, recording or busy), start(), and stop().
 */
export default function useVoiceInput({ onTranscript, enabled }) {
  const [status, setStatus] = useState("idle");
  const recorderRef = useRef(null);

  /** Ask for the microphone and record until stop() or the time limit. */
  const start = useCallback(async () => {
    if (!enabled || status !== "idle") return;

    let stream;
    /** Helper: release the microphone. */
    const finish = () => {
      stream?.getTracks().forEach(track => track.stop());
      setStatus("idle");
    };

    try {
      setStatus("recording");
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      });

      const mimeType = MIME_TYPES.find(type => MediaRecorder.isTypeSupported(type));
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : {});
      recorderRef.current = recorder;
      const chunks = [];
      const autoStop = setTimeout(() => stopRecorder(recorder), MAX_DURATION_MS - 100);

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };

      recorder.onerror = (event) => {
        console.error("MediaRecorder error:", event.error);
        clearTimeout(autoStop);
        finish();
      };

      recorder.onstop = async () => {
        clearTimeout(autoStop);
        setStatus("busy");
        try {
          const type = mimeType ?? 'audio/webm';
          const blob = new Blob(chunks, { type });
          if (blob.size < MIN_AUDIO_BYTES) throw new Error("No audio recorded");
          onTranscript(await transcribe(blob, type));
        } catch (err) {
          console.error("Voice input failed:", err);
        } finally {
          finish();
        }
      };

      recorder.start(CHUNK_INTERVAL_MS);
    } catch (err) {
      console.error("Failed to start recording:", err);
      finish();
    }
  }, [enabled, status, onTranscript]);

  /** End the recording, which starts the transcription. */
  const stop = useCallback(() => stopRecorder(recorderRef.current), []);

  return { status, start, stop };
}
