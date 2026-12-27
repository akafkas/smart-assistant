/**
 * Three moving dots, shown until the assistant does something.
 * As high as a line of text, so that nothing moves when the answer takes its place.
 */
export default function TypingIndicator() {
  return (
    <div role="status" aria-label="Waiting for the assistant" className="flex items-center gap-1 h-5">
      {[0, 100, 200].map((delay) => (
        <span
          key={delay}
          className="typing-dot w-1.5 h-1.5 rounded-full bg-gray-500"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </div>
  );
}
