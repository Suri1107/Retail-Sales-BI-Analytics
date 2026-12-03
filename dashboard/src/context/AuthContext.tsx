import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { User } from '../types';
import { apiService } from '../services/api';

interface AuthContextType {
  token: string | null;
  user: User | null;
  tenantId: string;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  isLoginModalOpen: boolean;
  openLoginModal: () => void;
  closeLoginModal: () => void;
  login: (email: string, password: string) => Promise<boolean>;
  logout: () => void;
  setTenantId: (tenant: string) => void;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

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

  const openLoginModal = () => {
    clearError();
    setIsLoginModalOpen(true);
  };

  const closeLoginModal = () => {
    clearError();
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
        password: password,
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
      let detail = 'Authentication failed. Please check credentials.';
      if (err.response?.data?.detail) {
        if (typeof err.response.data.detail === 'string') {
          detail = err.response.data.detail;
        } else if (Array.isArray(err.response.data.detail)) {
          detail = err.response.data.detail.map((d: any) => d.msg || d.detail).join('; ');
        }
      } else if (err.message) {
        detail = err.message;
      }
      setError(detail);
      return false;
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
        openLoginModal,
        closeLoginModal,
        login,
        logout,
        setTenantId,
        clearError,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
