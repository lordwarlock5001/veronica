import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowUp, Square } from 'lucide-react';
import ModelSelector from './ModelSelector';

const MAX_HEIGHT = 220;

export default function ChatInput({ onSend, onStop, isStreaming, autoFocusKey }) {
  const [text, setText] = useState('');
  const textareaRef = useRef(null);
  const canSend = text.trim().length > 0 && !isStreaming;

  useLayoutEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`;
  }, [text]);

  useEffect(() => {
    textareaRef.current?.focus();
  }, [autoFocusKey]);

  const submit = () => {
    if (!canSend) return;
    onSend(text);
    setText('');
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="composer">
      <form
        className="composer__box"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <textarea
          ref={textareaRef}
          className="composer__input"
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask Veronica about your code"
          aria-label="Message Veronica"
        />
        <div className="composer__toolbar">
          <ModelSelector />
          {isStreaming ? (
            <button type="button" className="composer__btn composer__btn--stop" onClick={onStop} aria-label="Stop generating" title="Stop generating">
              <Square size={14} fill="currentColor" />
            </button>
          ) : (
            <button type="submit" className="composer__btn" disabled={!canSend} aria-label="Send message" title="Send message">
              <ArrowUp size={18} />
            </button>
          )}
        </div>
      </form>
      <p className="composer__hint">
        <kbd>Enter</kbd> to send, <kbd>Shift</kbd> + <kbd>Enter</kbd> for a new line
      </p>
    </div>
  );
}
