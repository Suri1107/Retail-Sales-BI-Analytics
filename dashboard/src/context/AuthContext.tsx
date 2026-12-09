import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { User } from '../types';
import { apiService } from '../services/api';

export type AuthModalMode = 'login' | 'register';

interface AuthContextType {
  token: string | null;
  user: User | null;
  tenantId: string;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  isLoginModalOpen: boolean;
  authModalMode: AuthModalMode;
  openLoginModal: (mode?: AuthModalMode) => void;
  closeLoginModal: () => void;
  setAuthModalMode: (mode: AuthModalMode) => void;
  login: (email: string, password: string) => Promise<boolean>;
  signup: (
    fullName: string,
    email: string,
    password: string,
    confirmPassword: string
  ) => Promise<{ ok: boolean; email?: string; role?: string }>;
  logout: () => void;
  setTenantId: (tenant: string) => void;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const extractApiError = (err: any, fallback: string): string => {
  if (err?.response?.data?.detail) {
    if (typeof err.response.data.detail === 'string') {
      return err.response.data.detail;
    }
    if (Array.isArray(err.response.data.detail)) {
      return err.response.data.detail.map((d: any) => d.msg || d.detail).join('; ');
    }
  }
  return err?.message || fallback;
};

export const AuthProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('retail_bi_token'));
  const [user, setUser] = useState<User | null>(() => {
    const saved = localStorage.getItem('retail_bi_user');
    return saved ? JSON.parse(saved) : null;
  });
  const [tenantId, setTenantIdState] = useState<string>(() => {
    return localStorage.getItem('retail_bi_tenant') || 'TENANT_DEFAULT';
  });
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [isLoginModalOpen, setIsLoginModalOpen] = useState<boolean>(false);
  const [authModalMode, setAuthModalMode] = useState<AuthModalMode>('login');

  const openLoginModal = (mode: AuthModalMode = 'login') => {
    setError(null);
    setAuthModalMode(mode);
    setIsLoginModalOpen(true);
  };

  const closeLoginModal = () => {
    setError(null);
    setIsLoginModalOpen(false);
  };

  const setTenantId = (newTenant: string) => {
    setTenantIdState(newTenant);
    localStorage.setItem('retail_bi_tenant', newTenant);
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    localStorage.removeItem('retail_bi_token');
    localStorage.removeItem('retail_bi_user');
  };

  useEffect(() => {
    const handleUnauthorized = () => {
      logout();
      setAuthModalMode('login');
      setIsLoginModalOpen(true);
    };
    window.addEventListener('auth:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('auth:unauthorized', handleUnauthorized);
  }, []);

  // Restore authenticated session from localStorage
  useEffect(() => {
    let isMounted = true;

    const verifySession = async () => {
      const storedToken = localStorage.getItem('retail_bi_token');
      if (storedToken) {
        try {
          const profile = await apiService.getCurrentUser();
          if (isMounted) {
            setUser(profile);
            if (profile.tenant_id) {
              setTenantId(profile.tenant_id);
            }
            localStorage.setItem('retail_bi_user', JSON.stringify(profile));
          }
        } catch {
          if (isMounted) {
            logout();
          }
        }
      } else {
        if (isMounted) {
          setUser(null);
        }
      }
      if (isMounted) {
        setIsLoading(false);
      }
    };

    verifySession();

    return () => {
      isMounted = false;
    };
  }, [token]);

  const login = async (email: string, password: string): Promise<boolean> => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await apiService.login({
        username: email.trim(),
        password,
      });

      setToken(resp.access_token);
      localStorage.setItem('retail_bi_token', resp.access_token);

      const userProfile: User = {
        user_id: resp.user_id,
        email: resp.email,
        tenant_id: resp.tenant_id,
        role: resp.role,
      };
      setUser(userProfile);
      localStorage.setItem('retail_bi_user', JSON.stringify(userProfile));
      setTenantId(resp.tenant_id);
      setIsLoading(false);
      closeLoginModal();
      return true;
    } catch (err: any) {
      setIsLoading(false);
      setError(extractApiError(err, 'Authentication failed. Please check credentials.'));
      return false;
    }
  };

  const signup = async (
    fullName: string,
    email: string,
    password: string,
    confirmPassword: string
  ): Promise<{ ok: boolean; email?: string; role?: string }> => {
    setError(null);
    try {
      const created = await apiService.signup({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
        confirm_password: confirmPassword,
        tenant_id: tenantId || 'TENANT_DEFAULT',
      });
      return { ok: true, email: created.email, role: created.role };
    } catch (err: any) {
      setError(extractApiError(err, 'Account registration failed. Please review your details.'));
      return { ok: false };
    }
  };

  const clearError = () => setError(null);

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        tenantId,
        isAuthenticated: !!token && !!user,
        isLoading,
        error,
        isLoginModalOpen,
        authModalMode,
        openLoginModal,
        closeLoginModal,
        setAuthModalMode,
        login,
        signup,
        logout,
        setTenantId,
        clearError,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
