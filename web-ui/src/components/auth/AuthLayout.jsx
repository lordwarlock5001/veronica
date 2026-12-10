import Logo from '../common/Logo';

export default function AuthLayout({ title, subtitle, children, footer }) {
  return (
    <main className="auth">
      <div className="auth__panel">
        <Logo size={32} />
        <h1 className="auth__title">{title}</h1>
        {subtitle && <p className="auth__subtitle">{subtitle}</p>}
        {children}
        {footer && <p className="auth__footer">{footer}</p>}
      </div>
    </main>
  );
}
