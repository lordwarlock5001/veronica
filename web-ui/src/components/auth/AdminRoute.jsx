import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';

// The admin panel lives at /admin and is not linked from the chat app. Anyone who is not an
// admin is sent back to the chat. This is only a convenience: every admin API call is checked
// by the server, so hiding the page protects nothing on its own.
export default function AdminRoute() {
  const { user } = useAuth();
  const location = useLocation();

  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (user.role !== 'admin') return <Navigate to="/" replace />;
  return <Outlet />;
}
