import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { PortalRole, TenantDirectoryItem, User } from '../types';
import { apiService, clearClientAnalyticsCache } from '../services/api';

export type AuthModalMode = 'menu' | 'login' | 'register' | 'register-role' | 'admin';

const DEFAULT_TENANTS: TenantDirectoryItem[] = [
  { tenant_id: 'TENANT_DEFAULT', tenant_name: 'Primary Commercial Retail Tenant', region: 'Global', is_active: true },
  { tenant_id: 'TENANT_APAC', tenant_name: 'Asia-Pacific Retail Division', region: 'Asia-Pacific', is_active: true },
  { tenant_id: 'TENANT_EUR', tenant_name: 'European Retail Division', region: 'Europe', is_active: true },
  { tenant_id: 'TENANT_US', tenant_name: 'North American Operations', region: 'North America', is_active: true },
  { tenant_id: 'TENANT_SA', tenant_name: 'South American Operations', region: 'South America', is_active: true },
  { tenant_id: 'TENANT_MEA', tenant_name: 'Middle East & Africa Division', region: 'Middle East & Africa', is_active: true },
];

interface AuthContextType {
  token: string | null;
  user: User | null;
  tenantId: string;
  availableTenants: TenantDirectoryItem[];
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  isLoginModalOpen: boolean;
  authModalMode: AuthModalMode;
  openLoginModal: (mode?: AuthModalMode) => void;
  closeLoginModal: () => void;
  setAuthModalMode: (mode: AuthModalMode) => void;
  login: (email: string, password: string, expectedRole?: PortalRole) => Promise<boolean>;
  adminLogin: (email: string, password: string, mfaCode?: string) => Promise<boolean>;
  signup: (
    fullName: string,
    email: string,
    password: string,
    confirmPassword: string,
    selectedTenantId?: string,
    requestedRole?: PortalRole
  ) => Promise<{ ok: boolean; email?: string; role?: string; tenantId?: string }>;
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
  const [availableTenants, setAvailableTenants] = useState<TenantDirectoryItem[]>(DEFAULT_TENANTS);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [isLoginModalOpen, setIsLoginModalOpen] = useState<boolean>(false);
  const [authModalMode, setAuthModalMode] = useState<AuthModalMode>('menu');

  const openLoginModal = (mode: AuthModalMode = 'menu') => {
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
    const activeToken = localStorage.getItem('retail_bi_token');
    if (activeToken) {
      void fetch('/api/v1/auth/logout', {
        method: 'POST',
        keepalive: true,
        headers: { Authorization: `Bearer ${activeToken}` },
      }).catch(() => {});
    }
    clearClientAnalyticsCache();
    setToken(null);
    setUser(null);
    setTenantIdState('TENANT_DEFAULT');
    localStorage.removeItem('retail_bi_token');
    localStorage.removeItem('retail_bi_user');
    localStorage.removeItem('retail_bi_tenant');
    try {
      sessionStorage.clear();
    } catch {
      // Ignore storage restrictions
    }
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

  // Load authoritative active tenants from MySQL app_tenants
  useEffect(() => {
    let mounted = true;
    apiService
      .getActiveTenants()
      .then((resp) => {
        if (!mounted || !resp?.items?.length) return;
        setAvailableTenants(resp.items);
        setTenantIdState((current) => {
          // Never overwrite private customer workspace (WS_*) with public directory fallback
          if (current && current.startsWith('WS_')) {
            return current;
          }
          const valid = resp.items.some((t) => t.tenant_id === current);
          if (!valid) {
            const fallback = resp.items[0].tenant_id;
            localStorage.setItem('retail_bi_tenant', fallback);
            return fallback;
          }
          return current;
        });
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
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

  const login = async (email: string, password: string, expectedRole?: PortalRole): Promise<boolean> => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await apiService.login({
        username: email.trim(),
        password,
        expected_role: expectedRole,
      });

      setToken(resp.access_token);
      localStorage.setItem('retail_bi_token', resp.access_token);

      const userProfile: User = {
        user_id: resp.user_id,
        email: resp.email,
        tenant_id: resp.tenant_id,
        role: resp.role,
        is_platform_owner: Boolean(resp.is_platform_owner),
        mfa_verified: Boolean(resp.mfa_verified),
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

  const adminLogin = async (email: string, password: string, mfaCode?: string): Promise<boolean> => {
    setIsLoading(true);
    setError(null);
    try {
      const resp = await apiService.adminLogin({
        email: email.trim(),
        password,
        mfa_code: mfaCode?.trim() || undefined,
      });

      setToken(resp.access_token);
      localStorage.setItem('retail_bi_token', resp.access_token);

      const userProfile: User = {
        user_id: resp.user_id,
        email: resp.email,
        tenant_id: resp.tenant_id,
        role: resp.role,
        is_platform_owner: Boolean(resp.is_platform_owner),
        mfa_verified: Boolean(resp.mfa_verified),
      };
      setUser(userProfile);
      localStorage.setItem('retail_bi_user', JSON.stringify(userProfile));
      setTenantId(resp.tenant_id);
      setIsLoading(false);
      closeLoginModal();
      return true;
    } catch (err: any) {
      setIsLoading(false);
      setError(extractApiError(err, 'Administrator authentication failed.'));
      return false;
    }
  };

  const signup = async (
    fullName: string,
    email: string,
    password: string,
    confirmPassword: string,
    selectedTenantId?: string,
    requestedRole?: PortalRole
  ): Promise<{ ok: boolean; email?: string; role?: string; tenantId?: string }> => {
    setError(null);
    const targetTenant = (selectedTenantId || 'PRIVATE_WORKSPACE').trim();
    try {
      const created = await apiService.signup({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
        confirm_password: confirmPassword,
        tenant_id: targetTenant,
        requested_role: requestedRole,
      });
      setTenantId(created.tenant_id);
      return { ok: true, email: created.email, role: created.role, tenantId: created.tenant_id };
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
        availableTenants,
        isAuthenticated: !!token && !!user,
        isLoading,
        error,
        isLoginModalOpen,
        authModalMode,
        openLoginModal,
        closeLoginModal,
        setAuthModalMode,
        login,
        adminLogin,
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
