export function LogoMark({ size = 28 }) {
  return (
    <svg className="logo-mark" width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="var(--color-accent)" />
      <path d="M6.5 9l6 14 6-14" fill="none" stroke="var(--color-text)" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <rect className="logo-mark__cursor" x="20.5" y="20.4" width="5.5" height="2.6" rx="1.3" fill="var(--color-text)" />
    </svg>
  );
}

export default function Logo({ size = 28 }) {
  return (
    <span className="logo">
      <LogoMark size={size} />
      <span className="logo__name">Veronica</span>
    </span>
  );
}
