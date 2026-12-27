import { useEffect, useState } from 'react';
import { PenLine } from 'lucide-react';
import StatusLine from './StatusLine';

const APPEAR_AFTER_MS = 120;

/**
 * "Drafting response…", shown after the tools have finished and before the text starts.
 * Waits a moment, so that it does not flash when the answer follows immediately.
 */
export default function DraftingIndicator() {
  const [isVisible, setIsVisible] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setIsVisible(true), APPEAR_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);

  return isVisible && (
    <StatusLine icon={PenLine} label="Drafting response…" isRunning motion="pulse" />
  );
}
