import { useState } from 'react';
import { motion } from 'framer-motion';
import ChatFooter from './components/ChatFooter';
import ChatHeader from './components/ChatHeader';
import ChatInput from './components/ChatInput';
import ChatWindow from './components/ChatWindow';
import WelcomeScreen from './components/WelcomeScreen';
import useChatSocket from './hooks/useChatSocket';
import useVoiceOutput from './hooks/useVoiceOutput';

/** The chat application: the start screen first, then the conversation. */
export default function App() {
  const { messages, sendMessage } = useChatSocket();
  const [voiceInputEnabled, setVoiceInputEnabled] = useState(true);
  const [voiceOutputEnabled, setVoiceOutputEnabled] = useState(false);

  useVoiceOutput({ enabled: voiceOutputEnabled, messages });

  if (messages.length === 0) {
    return <WelcomeScreen onSend={sendMessage} voiceInputEnabled={voiceInputEnabled} />;
  }

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.5 }}
      className="flex flex-col h-screen bg-white"
    >
      <ChatHeader />
      <ChatWindow messages={messages} />
      <ChatInput onSend={sendMessage} voiceInputEnabled={voiceInputEnabled} />
      <ChatFooter
        voiceInputEnabled={voiceInputEnabled}
        setVoiceInputEnabled={setVoiceInputEnabled}
        voiceOutputEnabled={voiceOutputEnabled}
        setVoiceOutputEnabled={setVoiceOutputEnabled}
      />
    </motion.div>
  );
}
