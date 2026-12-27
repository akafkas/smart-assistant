import { useEffect, useReducer, useRef } from 'react';
import { feedbackAPI } from '../api/feedback';
import { WS_BASE_URL } from '../config';
import { chatReducer } from '../utils/chatReducer';

/** Helper: return this browser's user ID, creating it on the first visit. */
function getOrCreateUserId() {
  let id = localStorage.getItem("user_id");
  if (!id) {
    id = crypto.randomUUID();          // one-time
    localStorage.setItem("user_id", id);
  }
  return id;
}

/**
 * Connects to the backend and holds the messages of one conversation.
 * Each page load starts a new thread.
 * @returns {{messages: object[], sendMessage: (text: string) => void}}
 */
export default function useChatSocket() {
  const [messages, dispatch] = useReducer(chatReducer, []);
  const socketRef = useRef(null);

  useEffect(() => {
    if (socketRef.current) return;     // StrictMode runs effects twice in development
    const socket = new WebSocket(
      `${WS_BASE_URL}/ws/chat/${getOrCreateUserId()}/${crypto.randomUUID()}`);

    socket.onmessage = (message) => {
      const event = JSON.parse(message.data);
      if (event.type === "session") {
        feedbackAPI.setSessionToken(event.feedback_token);
      } else {
        dispatch({ type: 'received', event });
      }
    };

    socket.onerror = (error) => {
      console.error("WebSocket error", error);
    };

    socket.onclose = () => {
      socketRef.current = null;
      dispatch({ type: 'disconnected' });
    };

    socketRef.current = socket;
  }, []);

  /** Add a question to the conversation and send it. Blank text is ignored. */
  const sendMessage = (text) => {
    if (text.trim() === "") return;
    const isConnected = socketRef.current?.readyState === WebSocket.OPEN;
    dispatch({
      type: 'asked',
      text,
      isConnected,
      questionId: crypto.randomUUID(),
      answerId: crypto.randomUUID(),
    });
    if (isConnected) socketRef.current.send(text);
  };

  return { messages, sendMessage };
}
