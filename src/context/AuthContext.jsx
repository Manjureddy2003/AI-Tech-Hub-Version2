import { createContext, useContext, useEffect, useMemo, useState } from 'react';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const AUTH_STORAGE_KEY = 'ai-career-hub-auth-token';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(AUTH_STORAGE_KEY) || '');
  const [user, setUser] = useState(null);
  const [isAuthLoading, setIsAuthLoading] = useState(Boolean(localStorage.getItem(AUTH_STORAGE_KEY)));
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authMode, setAuthMode] = useState('login');
  const [authNotice, setAuthNotice] = useState('');
  const [termsModalOpen, setTermsModalOpen] = useState(false);
  const [termsAcceptanceRequired, setTermsAcceptanceRequired] = useState(false);

  useEffect(() => {
    if (!token) {
      setUser(null);
      setIsAuthLoading(false);
      return;
    }

    let ignore = false;

    const loadCurrentUser = async () => {
      setIsAuthLoading(true);
      try {
        const response = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });

        if (!response.ok) {
          throw new Error('Session expired');
        }

        const data = await response.json();
        if (!ignore) {
          setUser(data);
        }
      } catch {
        if (!ignore) {
          localStorage.removeItem(AUTH_STORAGE_KEY);
          setToken('');
          setUser(null);
        }
      } finally {
        if (!ignore) {
          setIsAuthLoading(false);
        }
      }
    };

    loadCurrentUser();

    return () => {
      ignore = true;
    };
  }, [token]);

  useEffect(() => {
    const resetToken = new URLSearchParams(window.location.search).get('reset_token');
    if (resetToken) {
      setAuthMode('reset');
      setAuthModalOpen(true);
    }
  }, []);

  const openAuthModal = (mode = 'login') => {
    setAuthMode(mode);
    setAuthModalOpen(true);
  };

  const closeAuthModal = () => {
    setAuthModalOpen(false);
  };

  useEffect(() => {
    if (!authNotice) return undefined;
    const timeoutId = window.setTimeout(() => {
      setAuthNotice('');
    }, 3500);
    return () => window.clearTimeout(timeoutId);
  }, [authNotice]);

  const requireLogin = (message = 'Please login to continue.', mode = 'login') => {
    setAuthNotice(message);
    openAuthModal(mode);
  };

  const authenticate = async (mode, payload) => {
    const response = await fetch(`${API_BASE_URL}/api/v1/auth/${mode}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Authentication failed. Please try again.');
    }

    localStorage.setItem(AUTH_STORAGE_KEY, data.access_token);
    setToken(data.access_token);
    setUser(data.user);
    setAuthModalOpen(false);
    setTermsAcceptanceRequired(true);
    setTermsModalOpen(true);
    return data.user;
  };

  const signup = (payload) => authenticate('signup', payload);
  const login = (payload) => authenticate('login', payload);
  const googleLogin = (credential) => authenticate('google', { credential });

  const requestPasswordReset = async (email) => {
    const response = await fetch(`${API_BASE_URL}/api/v1/auth/forgot-password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'Could not request a password reset.');
    return data.message;
  };

  const resetPassword = async (resetToken, newPassword) => {
    const response = await fetch(`${API_BASE_URL}/api/v1/auth/reset-password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token: resetToken, new_password: newPassword }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'Could not reset the password.');

    const url = new URL(window.location.href);
    url.searchParams.delete('reset_token');
    window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`);
    return data.message;
  };

  const logout = () => {
    localStorage.removeItem(AUTH_STORAGE_KEY);
    setToken('');
    setUser(null);
    setAuthModalOpen(false);
    setTermsModalOpen(false);
    setTermsAcceptanceRequired(false);
  };

  const openTermsModal = () => {
    setTermsAcceptanceRequired(false);
    setTermsModalOpen(true);
  };

  const closeTermsModal = () => {
    if (!termsAcceptanceRequired) setTermsModalOpen(false);
  };

  const acceptTerms = () => {
    setTermsAcceptanceRequired(false);
    setTermsModalOpen(false);
  };

  const authorizedFetch = (url, options = {}) => {
    const nextHeaders = {
      ...(options.headers || {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };

    return fetch(url, {
      ...options,
      headers: nextHeaders,
    });
  };

  const value = useMemo(
    () => ({
      token,
      user,
      isAuthenticated: Boolean(user && token),
      isAuthLoading,
      authModalOpen,
      authMode,
      authNotice,
      termsModalOpen,
      termsAcceptanceRequired,
      openAuthModal,
      closeAuthModal,
      requireLogin,
      signup,
      login,
      googleLogin,
      requestPasswordReset,
      resetPassword,
      openTermsModal,
      closeTermsModal,
      acceptTerms,
      logout,
      authorizedFetch,
    }),
    [token, user, isAuthLoading, authModalOpen, authMode, authNotice, termsModalOpen, termsAcceptanceRequired],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider.');
  }
  return context;
}
