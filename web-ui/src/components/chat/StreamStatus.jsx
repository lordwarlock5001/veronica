export default function StreamStatus({ phase, model }) {
  return (
    <span className={`stream-status stream-status--${phase}`} role="status">
      <span className="stream-status__dot" aria-hidden="true" />
      {phase === 'connecting' ? `Connecting to ${model.engine}` : 'Generating'}
    </span>
  );
}
