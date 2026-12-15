import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { Cpu, LayoutDashboard, LogOut, MessageSquare, Plug, Users } from 'lucide-react';
import Logo from '../common/Logo';
import { useAuth } from '../../context/AuthContext';

const NAV = [
  { to: '/admin', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/admin/users', label: 'Users', icon: Users },
  { to: '/admin/models', label: 'Models', icon: Cpu },
  { to: '/admin/providers', label: 'Providers', icon: Plug },
];

export default function AdminLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="admin">
      <aside className="admin__sidebar" aria-label="Admin navigation">
        <div className="admin__brand">
          <Logo />
          <span className="admin__tag">Admin</span>
        </div>
        <nav className="admin__nav">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className="admin__link">
              <Icon size={17} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="admin__foot">
          <NavLink to="/" className="admin__link">
            <MessageSquare size={17} aria-hidden="true" />
            Back to chat
          </NavLink>
          <div className="admin__me">
            <span className="admin__me-text">
              <strong>{user.name}</strong>
              <span>{user.email}</span>
            </span>
            <button
              type="button"
              className="icon-btn"
              aria-label="Log out"
              title="Log out"
              onClick={() => {
                logout();
                navigate('/login', { replace: true });
              }}
            >
              <LogOut size={17} />
            </button>
          </div>
        </div>
      </aside>
      <main className="admin__main">
        <Outlet />
      </main>
    </div>
  );
}
