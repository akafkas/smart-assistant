import useChatScroll from '../hooks/useChatScroll';
import ChatMessage from './ChatMessage';
import ScrollToBottomButton from './ScrollToBottomButton';

/** The scrolling list of messages, with the button that leads back to the latest one. */
export default function ChatWindow({ messages }) {
  const lastQuestion = messages.findLast((message) => message.sender === 'user');
  const { containerRef, contentRef, isPinned, hasNewContent, scrollToBottom } =
    useChatScroll(lastQuestion?.clientId);

  return (
    <div className="relative flex-1 min-h-0">
      <div ref={containerRef} className="h-full overflow-y-auto p-4">
        {/* Centered messages max-width container */}
        <div ref={contentRef} className="max-w-2xl mx-auto space-y-4">
          {messages.map((message) => (
            <ChatMessage key={message.clientId} message={message} />
          ))}
        </div>
      </div>
      <ScrollToBottomButton
        isVisible={!isPinned}
        hasNewContent={hasNewContent}
        onClick={scrollToBottom}
      />
    </div>
  );
}
