import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';

const STICK_THRESHOLD = 96;

// Keeps a scroll container pinned to the bottom while content grows, unless
// the reader has scrolled up to look at something earlier.
export function useAutoScroll(dependency, resetKey) {
  const ref = useRef(null);
  const stickRef = useRef(true);
  const [isAtBottom, setIsAtBottom] = useState(true);

  const scrollToBottom = useCallback((behavior = 'auto') => {
    const el = ref.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior });
    stickRef.current = true;
    setIsAtBottom(true);
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const onScroll = () => {
      const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < STICK_THRESHOLD;
      stickRef.current = atBottom;
      setIsAtBottom(atBottom);
    };
    el.addEventListener('scroll', onScroll, { passive: true });
    return () => el.removeEventListener('scroll', onScroll);
  }, []);

  useLayoutEffect(() => {
    scrollToBottom();
  }, [resetKey, scrollToBottom]);

  useLayoutEffect(() => {
    if (stickRef.current) {
      const el = ref.current;
      if (el) el.scrollTop = el.scrollHeight;
    }
  }, [dependency]);

  return { ref, isAtBottom, scrollToBottom };
}
