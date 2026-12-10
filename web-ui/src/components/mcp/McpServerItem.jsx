import { Trash2, Wrench } from 'lucide-react';
import Button, { IconButton } from '../common/Button';
import McpStatus from './McpStatus';

export default function McpServerItem({ server, onToggle, onRemove }) {
  const connected = server.status === 'connected';
  return (
    <li className="mcp-server">
      <div className="mcp-server__head">
        <div className="mcp-server__identity">
          <span className="mcp-server__name">{server.name}</span>
          <span className="mcp-server__url">{server.url}</span>
        </div>
        <McpStatus status={server.status} />
      </div>

      <div className="mcp-server__tools">
        <Wrench size={14} aria-hidden="true" />
        {server.tools.length ? (
          <ul aria-label={`Tools from ${server.name}`}>
            {server.tools.map((tool) => (
              <li key={tool} className="tool-chip">
                {tool}
              </li>
            ))}
          </ul>
        ) : (
          <span className="mcp-server__no-tools">Tools appear here once the server connects.</span>
        )}
      </div>

      <div className="mcp-server__actions">
        <Button variant="secondary" size="sm" onClick={() => onToggle(server.id)}>
          {connected ? 'Disconnect' : 'Connect'}
        </Button>
        <IconButton label={`Remove ${server.name}`} onClick={() => onRemove(server)}>
          <Trash2 size={16} />
        </IconButton>
      </div>
    </li>
  );
}
