import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { prefersReducedMotion } from '../utils/motion';

const NEAR_BOTTOM_PX = 120;
const SHORT_DISTANCE_PX = 60;
const FOLLOW_INTERVAL_MS = 80;
const SMOOTH_SCROLL_MS = 500;    // roughly how long a smooth scroll takes

/** Helper: how many pixels remain below the visible part. */
const distanceToBottom = (element) =>
  element.scrollHeight - element.scrollTop - element.clientHeight;

/**
 * Follows new content while the user is at the bottom, and stays out of the way
 * while they read earlier messages.
 * @param {string} turnId - Changes with every new question, which scrolls to the bottom.
 * @returns {object} containerRef and contentRef for the scrolling element and its content,
 * isPinned, hasNewContent, and scrollToBottom().
 */
export default function useChatScroll(turnId) {
  const containerRef = useRef(null);
  const contentRef = useRef(null);
  const pinnedRef = useRef(true);
  const lastScrollAtRef = useRef(0);
  const smoothUntilRef = useRef(0);
  const [isPinned, setIsPinned] = useState(true);
  const [hasNewContent, setHasNewContent] = useState(false);

  /** Helper: turn following on or off. Turning it on clears the new-content mark. */
  const setPinned = useCallback((pinned) => {
    pinnedRef.current = pinned;
    setIsPinned(pinned);
    if (pinned) setHasNewContent(false);
  }, []);

  /** Go to the latest message and follow it again. Long distances scroll smoothly. */
  const scrollToBottom = useCallback(() => {
    const container = containerRef.current;
    setPinned(true);
    if (distanceToBottom(container) <= SHORT_DISTANCE_PX || prefersReducedMotion()) {
      container.scrollTop = container.scrollHeight;
    } else {
      smoothUntilRef.current = Date.now() + SMOOTH_SCROLL_MS;
      container.scrollTo({ top: container.scrollHeight, behavior: 'smooth' });
    }
  }, [setPinned]);

  // Start at the bottom, and return there with every new question
  const isFirstTurnRef = useRef(true);
  useLayoutEffect(() => {
    if (isFirstTurnRef.current) {
      isFirstTurnRef.current = false;
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    } else {
      scrollToBottom();
    }
  }, [turnId, scrollToBottom]);

  useEffect(() => {
    const container = containerRef.current;
    let lastTop = container.scrollTop;
    let lastHeight = container.scrollHeight;
    let timer = null;

    /** Stop following when the user scrolls up, and resume near the bottom. */
    const onScroll = () => {
      const isNearBottom = distanceToBottom(container) <= NEAR_BOTTOM_PX;
      // Only moving up means the user wants to read; our own scrolling moves down.
      const movedUp = container.scrollTop < lastTop;
      lastTop = container.scrollTop;
      if (isNearBottom !== pinnedRef.current && (isNearBottom || movedUp)) setPinned(isNearBottom);
    };

    /** Move to the bottom, unless the user has scrolled up meanwhile. */
    const follow = () => {
      timer = null;
      if (!pinnedRef.current) return;
      lastScrollAtRef.current = Date.now();
      container.scrollTop = container.scrollHeight;
    };

    // Reports new text, new rows, and changes of the window size
    const observer = new ResizeObserver(() => {
      const hasGrown = container.scrollHeight > lastHeight;
      lastHeight = container.scrollHeight;
      if (!pinnedRef.current) {
        if (hasGrown) setHasNewContent(true);
      } else if (timer === null) {
        const next = Math.max(lastScrollAtRef.current + FOLLOW_INTERVAL_MS, smoothUntilRef.current);
        timer = setTimeout(follow, Math.max(0, next - Date.now()));
      }
    });

    container.addEventListener('scroll', onScroll, { passive: true });
    observer.observe(container);
    observer.observe(contentRef.current);
    return () => {
      container.removeEventListener('scroll', onScroll);
      observer.disconnect();
      clearTimeout(timer);
    };
  }, [setPinned]);

  return { containerRef, contentRef, isPinned, hasNewContent, scrollToBottom };
}
