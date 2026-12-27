import { useEffect, useRef, useState } from 'react';
import { prefersReducedMotion } from '../utils/motion';
import { nextLength, REVEAL_INTERVAL_MS } from '../utils/streamingText';

/**
 * The part of a growing text to display now. The text itself is always complete;
 * this only evens out the pace at which it appears.
 * @param {string} text - Everything received so far.
 * @returns {string} The beginning of the text, or all of it with reduced motion.
 */
export default function useRevealedText(text) {
  const [shown, setShown] = useState(0);
  const textRef = useRef(text);
  textRef.current = text;

  const isBehind = shown < text.length && !prefersReducedMotion();

  useEffect(() => {
    if (!isBehind) return;
    const timer = setInterval(
      () => setShown((length) => nextLength(textRef.current, length)), REVEAL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [isBehind]);

  return isBehind ? text.slice(0, shown) : text;
}
