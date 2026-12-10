import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { MCP_SERVERS } from '../services/mockData';
import { readJSON, writeJSON, createId } from '../services/storage';

// Dummy MCP state. No real MCP connections are made yet.
const McpContext = createContext(null);

export function McpProvider({ children }) {
  const [servers, setServers] = useState(() => readJSON('mcpServers', MCP_SERVERS));

  useEffect(() => {
    writeJSON('mcpServers', servers);
  }, [servers]);

  const addServer = useCallback(({ name, url }) => {
    setServers((prev) => [
      ...prev,
      { id: createId('mcp'), name: name.trim(), url: url.trim(), status: 'pending', tools: [] },
    ]);
  }, []);

  const toggleServer = useCallback((id) => {
    setServers((prev) =>
      prev.map((s) => (s.id === id ? { ...s, status: s.status === 'connected' ? 'disconnected' : 'connected' } : s)),
    );
  }, []);

  const removeServer = useCallback((id) => {
    setServers((prev) => prev.filter((s) => s.id !== id));
  }, []);

  const value = useMemo(
    () => ({
      servers,
      connectedCount: servers.filter((s) => s.status === 'connected').length,
      addServer,
      toggleServer,
      removeServer,
    }),
    [servers, addServer, toggleServer, removeServer],
  );

  return <McpContext.Provider value={value}>{children}</McpContext.Provider>;
}

export function useMcp() {
  const context = useContext(McpContext);
  if (!context) throw new Error('useMcp must be used inside McpProvider');
  return context;
}
