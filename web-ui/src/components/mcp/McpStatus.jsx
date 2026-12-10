const LABELS = {
  connected: 'Connected',
  disconnected: 'Disconnected',
  pending: 'Not connected yet',
};

export default function McpStatus({ status }) {
  return (
    <span className={`mcp-status mcp-status--${status}`}>
      <span className="mcp-status__dot" aria-hidden="true" />
      {LABELS[status] ?? status}
    </span>
  );
}
