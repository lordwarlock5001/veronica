import { Menu } from 'lucide-react';
import { IconButton } from '../common/Button';
import StreamStatus from './StreamStatus';

export default function ChatHeader({ title, model, stream, onMenu, notice }) {
  return (
    <header className="chat-header">
      <IconButton label="Open sidebar" className="chat-header__menu" onClick={onMenu}>
        <Menu size={20} />
      </IconButton>
      <h1 className="chat-header__title">{title}</h1>
      <div className="chat-header__status">
        {notice && (
          <span className="chat-header__notice" role="status">
            {notice}
          </span>
        )}
        {stream && <StreamStatus phase={stream.phase} model={model} />}
        <span className="env-badge" data-env={model.environment.toLowerCase()} title={`${model.name}`}>
          <span className="env-badge__env">{model.environment}</span>
          <span className="env-badge__model">{model.modelId}</span>
        </span>
      </div>
    </header>
  );
}
