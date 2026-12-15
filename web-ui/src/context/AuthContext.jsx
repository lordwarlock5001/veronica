import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import * as authService from '../services/authService';
import { onSessionExpired } from '../services/apiClient';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => authService.getSessionUser());

  // The refresh token was rejected (expired, or the account was deactivated): back to the login page.
  useEffect(() => onSessionExpired(() => setUser(null)), []);

  const login = useCallback(async (email, password) => {
    setUser(await authService.login(email, password));
  }, []);

  const signup = useCallback(async (details) => {
    setUser(await authService.signup(details));
  }, []);

  const logout = useCallback(() => {
    authService.logout();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, login, signup, logout }), [user, login, signup, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
