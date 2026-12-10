import { useCallback } from 'react';
import { ArrowDown } from 'lucide-react';
import MessageItem from './MessageItem';
import { useAutoScroll } from '../../hooks/useAutoScroll';
import { useChats } from '../../context/ChatContext';

export default function MessageList({ chat }) {
  const { retry, activeStream } = useChats();
  const last = chat.messages.at(-1);
  const { ref, isAtBottom, scrollToBottom } = useAutoScroll(
    `${chat.messages.length}:${last?.content.length}:${last?.status}`,
    chat.id,
  );

  const handleRetry = useCallback((messageId) => retry(chat.id, messageId), [retry, chat.id]);

  return (
    <div className="messages">
      <div className="messages__scroll" ref={ref}>
        <div className="messages__inner">
          {chat.messages.map((message, index) => (
            <MessageItem
              key={message.id}
              message={message}
              canRetry={!activeStream && message.role === 'assistant' && index === chat.messages.length - 1}
              onRetry={handleRetry}
            />
          ))}
        </div>
      </div>
      {!isAtBottom && (
        <button type="button" className="messages__jump" onClick={() => scrollToBottom('smooth')}>
          <ArrowDown size={15} /> Jump to latest
        </button>
      )}
    </div>
  );
}
