import { memo } from 'react';
import { AlertCircle, Check, Copy, RotateCcw, Square } from 'lucide-react';
import { LogoMark } from '../common/Logo';
import MarkdownRenderer from './MarkdownRenderer';
import TypingIndicator from './TypingIndicator';
import { useCopy } from '../../hooks/useCopy';

function UserMessage({ message }) {
  return (
    <article className="message message--user" aria-label="Your message">
      <div className="message__bubble">{message.content}</div>
    </article>
  );
}

function AssistantMessage({ message, onRetry, canRetry }) {
  const { copied, copy } = useCopy();
  // The reply was written by the model stored on the message, which may no longer be in the list.
  const model = { label: message.modelName ?? message.modelId ?? 'Model', modelId: message.modelRef ?? '' };
  const { status } = message;
  const isLive = status === 'pending' || status === 'streaming';

  return (
    <article className="message message--assistant" aria-label="Veronica’s reply" aria-busy={isLive}>
      <div className="message__avatar">
        <LogoMark size={26} />
      </div>
      <div className="message__body">
        <div className="message__meta">
          <span className="message__author">Veronica</span>
          <span className="message__model">{model.label}</span>
        </div>

        {status === 'pending' ? (
          <TypingIndicator label={`Waiting for ${model.modelId || model.label}`} />
        ) : (
          message.content && <MarkdownRenderer content={message.content} streaming={status === 'streaming'} />
        )}

        {status === 'error' && (
          <div className="message__error" role="alert">
            <AlertCircle size={18} aria-hidden="true" />
            <div>
              <p className="message__error-title">The response couldn’t be completed.</p>
              <p>{message.error}</p>
            </div>
            {canRetry && (
              <button type="button" className="message__action" onClick={() => onRetry(message.id)}>
                <RotateCcw size={14} /> Retry
              </button>
            )}
          </div>
        )}

        {status === 'stopped' && (
          <div className="message__note">
            <Square size={12} aria-hidden="true" />
            {message.content ? 'You stopped this response.' : 'You stopped this response before it started.'}
            {canRetry && (
              <button type="button" className="message__action" onClick={() => onRetry(message.id)}>
                <RotateCcw size={14} /> Regenerate
              </button>
            )}
          </div>
        )}

        {status === 'done' && (
          <div className="message__actions">
            <button type="button" className="message__action" onClick={() => copy(message.content)}>
              {copied ? <Check size={14} /> : <Copy size={14} />}
              {copied ? 'Copied' : 'Copy'}
            </button>
            {canRetry && (
              <button type="button" className="message__action" onClick={() => onRetry(message.id)}>
                <RotateCcw size={14} /> Regenerate
              </button>
            )}
          </div>
        )}
      </div>
    </article>
  );
}

function MessageItem({ message, onRetry, canRetry }) {
  return message.role === 'user' ? (
    <UserMessage message={message} />
  ) : (
    <AssistantMessage message={message} onRetry={onRetry} canRetry={canRetry} />
  );
}

export default memo(MessageItem);
