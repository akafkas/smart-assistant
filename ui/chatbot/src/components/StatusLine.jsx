/**
 * One line telling what the assistant is doing or has done.
 * @param {React.ComponentType} props.icon
 * @param {string} props.label
 * @param {boolean} props.isRunning - Animates the icon and the label.
 * @param {'rotate'|'pulse'} props.motion - How the icon moves while running.
 * @param {React.ReactNode} props.children - Shown after the label, for example rating buttons.
 */
export default function StatusLine({ icon: Icon, label, isRunning = false, motion, children }) {
  return (
    <div className="status-line group/status flex items-start gap-2 py-1 text-[13px] font-medium leading-5 text-gray-500">
      {/* A new key restarts the short fade when the icon changes */}
      <span key={isRunning ? 'running' : 'finished'} className="status-enter shrink-0 mt-0.5">
        <Icon size={16} aria-hidden="true" className={isRunning ? `status-${motion}` : ''} />
      </span>
      <span role="status" className={`min-w-0 break-words ${isRunning ? 'status-shimmer' : ''}`}>
        {label}
      </span>
      {children}
    </div>
  );
}
