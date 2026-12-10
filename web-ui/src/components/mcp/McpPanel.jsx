import { useState } from 'react';
import { Plus } from 'lucide-react';
import Button from '../common/Button';
import McpServerItem from './McpServerItem';
import AddMcpServerModal from './AddMcpServerModal';
import { useMcp } from '../../context/McpContext';

export default function McpPanel() {
  const { servers, connectedCount, addServer, toggleServer, removeServer } = useMcp();
  const [adding, setAdding] = useState(false);
  const toolCount = servers.filter((s) => s.status === 'connected').reduce((sum, s) => sum + s.tools.length, 0);

  const handleRemove = (server) => {
    if (window.confirm(`Remove ${server.name}? Veronica will lose access to its tools.`)) removeServer(server.id);
  };

  return (
    <div className="mcp-panel">
      <div className="mcp-panel__summary">
        <p>
          {connectedCount} of {servers.length} servers connected, giving Veronica {toolCount} {toolCount === 1 ? 'tool' : 'tools'}.
        </p>
        <Button size="sm" onClick={() => setAdding(true)}>
          <Plus size={16} /> Add MCP server
        </Button>
      </div>

      {servers.length ? (
        <ul className="mcp-panel__list">
          {servers.map((server) => (
            <McpServerItem key={server.id} server={server} onToggle={toggleServer} onRemove={handleRemove} />
          ))}
        </ul>
      ) : (
        <p className="mcp-panel__empty">No MCP servers yet. Add one to let Veronica use tools like GitHub or your docs.</p>
      )}

      {adding && <AddMcpServerModal onAdd={addServer} onClose={() => setAdding(false)} />}
    </div>
  );
}
