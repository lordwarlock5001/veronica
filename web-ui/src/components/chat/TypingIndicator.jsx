export default function TypingIndicator({ label }) {
  return (
    <div className="typing" role="status">
      <span className="typing__dots" aria-hidden="true">
        <span />
        <span />
        <span />
      </span>
      <span className="typing__label">{label}</span>
    </div>
  );
}
