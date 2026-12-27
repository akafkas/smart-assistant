import { Bot } from 'lucide-react';
import { motion } from 'framer-motion';

/** Title bar of the conversation. */
export default function ChatHeader() {
  return (
    <header className="p-4 flex items-center justify-center border-b border-gray-200 bg-white">
      <motion.div
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.3 }}
        className="flex items-center gap-2"
      >
        <div className="p-2 rounded-full bg-blue-100">
          <Bot size={20} className="text-blue-600" />
        </div>
        <h1 className="font-bold text-lg">Smart Assistant</h1>
      </motion.div>
    </header>
  );
}
