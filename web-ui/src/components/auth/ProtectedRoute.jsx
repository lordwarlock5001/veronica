import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ChatProvider } from '../../context/ChatContext';
import { McpProvider } from '../../context/McpContext';

export default function ProtectedRoute() {
  const { user } = useAuth();
  const location = useLocation();

  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;

  return (
    <ChatProvider key={user.id}>
      <McpProvider>
        <Outlet />
      </McpProvider>
    </ChatProvider>
  );
}
