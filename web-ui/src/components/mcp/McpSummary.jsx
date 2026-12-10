import { Link } from 'react-router-dom';
import { Plug } from 'lucide-react';
import { useMcp } from '../../context/McpContext';

export default function McpSummary() {
  const { servers, connectedCount } = useMcp();
  return (
    <Link to="/settings#mcp" className="sidebar__link mcp-summary">
      <Plug size={18} />
      <span className="mcp-summary__text">MCP servers</span>
      <span className={`mcp-summary__count ${connectedCount ? 'is-live' : ''}`}>
        {connectedCount}/{servers.length}
      </span>
    </Link>
  );
}
