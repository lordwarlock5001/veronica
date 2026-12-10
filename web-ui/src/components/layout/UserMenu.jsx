import { LogOut } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { IconButton } from '../common/Button';

function initials(name) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('');
}

export default function UserMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="user">
      <span className="user__avatar" aria-hidden="true">
        {initials(user.name) || '?'}
      </span>
      <span className="user__info">
        <span className="user__name">{user.name}</span>
        <span className="user__email">{user.email}</span>
      </span>
      <IconButton
        label="Log out"
        onClick={() => {
          logout();
          navigate('/login', { replace: true });
        }}
      >
        <LogOut size={17} />
      </IconButton>
    </div>
  );
}
