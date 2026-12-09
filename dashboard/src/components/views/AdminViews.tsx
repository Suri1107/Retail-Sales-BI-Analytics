import React, { useEffect, useState } from 'react';
import {
  Shield,
  Building,
  Activity,
  UserPlus,
  Settings,
  CheckCircle2,
  RefreshCw,
  LogIn,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { apiService } from '../../services/api';
import {
  ActivityLogItem,
  LoginHistoryItem,
  TenantSettings,
  UserPreferences,
  UserSummaryItem,
} from '../../types';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { AnimatedPage } from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';

interface AdminViewsProps {
  viewType: 'admin-tenants' | 'admin-security' | 'admin-activity' | 'admin-settings';
  refreshTrigger?: number;
}

export const AdminViews: React.FC<AdminViewsProps> = ({ viewType, refreshTrigger = 0 }) => {
  const { isAuthenticated, tenantId, user } = useAuth();
  const isAdmin = user?.role === 'ADMIN' || user?.role === 'TENANT_ADMIN';

  const [loginHistory, setLoginHistory] = useState<LoginHistoryItem[]>([]);
  const [activityLogs, setActivityLogs] = useState<ActivityLogItem[]>([]);
  const [usersList, setUsersList] = useState<UserSummaryItem[]>([]);
  const [preferences, setPreferences] = useState<UserPreferences>({
    default_tab: 'overview',
    default_date_range: 'LAST_30_DAYS',
    default_sort_by: 'net_revenue',
    filters_json: {},
    ui_settings_json: {},
  });
  const [tenantSettings, setTenantSettings] = useState<TenantSettings>({
    default_currency: 'GBP',
    timezone: 'UTC',
    retention_days: 365,
    max_upload_mb: 50,
    settings_json: {},
  });
  const [loading, setLoading] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  // Registration form
  const [regEmail, setRegEmail] = useState('');
  const [regName, setRegName] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regRole, setRegRole] = useState<'ADMIN' | 'ANALYST' | 'AUDITOR' | 'OPERATOR'>('ANALYST');

  const loadAdminPersistence = async () => {
    if (!isAuthenticated) return;
    if (viewType !== 'admin-activity' && viewType !== 'admin-settings') return;
    setLoading(true);
    setErrMsg(null);
    try {
      if (viewType === 'admin-activity') {
        const [lh, act] = await Promise.all([
          apiService.getLoginHistory(50).catch(() => ({ items: [], total_count: 0 })),
          apiService.getActivityLogs(50).catch(() => ({ items: [], total_count: 0 })),
        ]);
        setLoginHistory(lh.items);
        setActivityLogs(act.items);
      } else {
        const [prefs, tset, usrs] = await Promise.all([
          apiService.getUserPreferences().catch(() => null),
          apiService.getTenantSettings().catch(() => null),
          isAdmin || user?.role === 'AUDITOR'
            ? apiService.getUsers().catch(() => ({ items: [], total_count: 0 }))
            : Promise.resolve({ items: [], total_count: 0 }),
        ]);
        if (prefs) setPreferences(prefs);
        if (tset) setTenantSettings(tset);
        setUsersList(usrs.items);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAdminPersistence();
  }, [isAuthenticated, viewType, refreshTrigger]);

  const handleRegisterUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    setStatusMsg(null);
    try {
      const created = await apiService.registerUser({
        email: regEmail,
        full_name: regName,
        password: regPassword,
        role: regRole,
      });
      setUsersList((prev) => [created, ...prev]);
      setRegEmail('');
      setRegName('');
      setRegPassword('');
      setStatusMsg(`Registered user ${created.email} (${created.role}) in MySQL.`);
    } catch (err: any) {
      setErrMsg(err.response?.data?.detail || err.message || 'User registration failed.');
    }
  };

  const handleSavePreferences = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    setStatusMsg(null);
    try {
      const saved = await apiService.saveUserPreferences(preferences);
      setPreferences(saved);
      setStatusMsg('User dashboard preferences saved to MySQL.');
    } catch (err: any) {
      setErrMsg(err.response?.data?.detail || err.message || 'Failed to save preferences.');
    }
  };

  const handleSaveTenantSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    setStatusMsg(null);
    try {
      const saved = await apiService.updateTenantSettings(tenantSettings);
      setTenantSettings(saved);
      setStatusMsg('Tenant settings saved to MySQL.');
    } catch (err: any) {
      setErrMsg(err.response?.data?.detail || err.message || 'Failed to update tenant settings.');
    }
  };

  const tenants = [
    { id: 'TENANT_DEFAULT', name: 'Default Enterprise Tenant', region: 'Global', active: true, rls: 'Enforced' },
    { id: 'TENANT_EUR', name: 'European Retail Division', region: 'Europe (EUR)', active: true, rls: 'Enforced' },
    { id: 'TENANT_US', name: 'North American Operations', region: 'North America (USD)', active: true, rls: 'Enforced' },
  ];

  const roles = [
    { role: 'ADMIN', permissions: 'Full administration, user registration, dataset activation, ML model training, tenant settings' },
    { role: 'ANALYST', permissions: 'Read-only queries to Gold analytical views, saved reports & ML inference within tenant boundary' },
    { role: 'AUDITOR', permissions: 'Inspection of data quality tables, login history, activity audit logs, and manifest lineage' },
    { role: 'OPERATOR', permissions: 'Dataset upload initiation, Medallion pipeline processing, and staging status checks' },
  ];

  if ((viewType === 'admin-activity' || viewType === 'admin-settings') && !isAuthenticated) {
    return (
      <AuthRequiredState
        title="Administration Persistence Authentication Required"
        description="Please sign in to view login history, activity audit trails, user accounts, and saved preferences."
      />
    );
  }

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            {viewType === 'admin-tenants' && <Building className="w-5 h-5 text-[#2855B8]" />}
            {viewType === 'admin-security' && <Shield className="w-5 h-5 text-[#25B8BA]" />}
            {viewType === 'admin-activity' && <Activity className="w-5 h-5 text-[#2855B8]" />}
            {viewType === 'admin-settings' && <Settings className="w-5 h-5 text-[#2855B8]" />}
            <span>
              {viewType === 'admin-tenants'
                ? 'Tenant Directory & Boundary Management'
                : viewType === 'admin-security'
                ? 'Role-Based Access Control (RBAC)'
                : viewType === 'admin-activity'
                ? 'User Activity & Login Audit History'
                : 'User Management & Saved Preferences'}
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'admin-tenants'
              ? 'Multi-tenant database isolation, session context bindings, and tenant configuration'
              : viewType === 'admin-security'
              ? 'Enterprise security principal governance and database least-privilege matrix'
              : viewType === 'admin-activity'
              ? 'Immutable MySQL login records and user action audit logs scoped to your tenant'
              : 'Persistent user registration, dashboard preferences, and tenant configuration'}
          </p>
        </div>

        {(viewType === 'admin-activity' || viewType === 'admin-settings') && (
          <button
            onClick={loadAdminPersistence}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold hover:bg-slate-50"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Refresh</span>
          </button>
        )}
      </div>

      {statusMsg && (
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          <span>{statusMsg}</span>
        </div>
      )}
      {errMsg && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">{errMsg}</div>
      )}

      {loading ? (
        <LoadingSkeleton rows={5} />
      ) : viewType === 'admin-tenants' ? (
        <div className="bi-card p-0 overflow-hidden bg-white">
          <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-700">Registered Platform Tenants</span>
            <span className="text-xs font-mono text-slate-400">Current context: {tenantId}</span>
          </div>
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold">
              <tr>
                <th className="py-3 px-4">Tenant Identifier</th>
                <th className="py-3 px-4">Organization Name</th>
                <th className="py-3 px-4">Region</th>
                <th className="py-3 px-4 text-center">Status</th>
                <th className="py-3 px-4 text-center">Row-Level Security</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {tenants.map((t) => (
                <tr key={t.id} className="hover:bg-slate-50 transition-colors">
                  <td className="py-3 px-4 font-mono font-bold text-[#2855B8]">{t.id}</td>
                  <td className="py-3 px-4 text-slate-800 font-medium">{t.name}</td>
                  <td className="py-3 px-4 text-slate-600">{t.region}</td>
                  <td className="py-3 px-4 text-center">
                    <span className="px-2 py-0.5 rounded-full bg-[#ECFDF5] text-[#10B981] font-semibold text-[10px] border border-[#A7F3D0]">
                      Active
                    </span>
                  </td>
                  <td className="py-3 px-4 text-center">
                    <span className="px-2 py-0.5 rounded-full bg-blue-50 text-[#2855B8] font-semibold text-[10px] border border-blue-200">
                      {t.rls}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : viewType === 'admin-security' ? (
        <div className="bi-card p-0 overflow-hidden bg-white">
          <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-700">Platform Security Matrix</span>
            <span className="text-xs font-mono text-slate-400">Authenticated: {user?.role || 'Guest'}</span>
          </div>
          <div className="p-4 space-y-3">
            {roles.map((r) => (
              <div key={r.role} className="p-3.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] flex items-start gap-3">
                <span className="px-2.5 py-1 rounded-md bg-[#152747] text-white font-mono font-bold text-xs">
                  {r.role}
                </span>
                <p className="text-xs text-slate-600 mt-0.5 leading-relaxed">{r.permissions}</p>
              </div>
            ))}
          </div>
        </div>
      ) : viewType === 'admin-activity' ? (
        <div className="space-y-6">
          {/* Login History Table */}
          <div className="bi-card p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-bold text-slate-900 flex items-center gap-2">
                <LogIn className="w-4 h-4 text-[#2855B8]" />
                <span>Authentication & Login History</span>
              </span>
              <span className="text-xs font-mono text-slate-400">{loginHistory.length} records</span>
            </div>
            <div className="overflow-x-auto max-h-[320px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-2.5 px-4">ID</th>
                    <th className="py-2.5 px-4">Email</th>
                    <th className="py-2.5 px-4">Status</th>
                    <th className="py-2.5 px-4">IP Address</th>
                    <th className="py-2.5 px-4">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {loginHistory.map((lh) => (
                    <tr key={lh.login_id} className="hover:bg-slate-50">
                      <td className="py-2 px-4 font-mono text-slate-500">#{lh.login_id}</td>
                      <td className="py-2 px-4 font-medium text-slate-800">{lh.email}</td>
                      <td className="py-2 px-4">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold ${
                            lh.login_status === 'SUCCESS'
                              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                              : 'bg-red-50 text-red-700 border border-red-200'
                          }`}
                        >
                          {lh.login_status}
                        </span>
                      </td>
                      <td className="py-2 px-4 font-mono text-slate-500">{lh.ip_address || '—'}</td>
                      <td className="py-2 px-4 text-slate-500 text-[11px]">{lh.logged_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* User Activity Audit Logs */}
          <div className="bi-card p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-bold text-slate-900 flex items-center gap-2">
                <Activity className="w-4 h-4 text-[#25B8BA]" />
                <span>User Activity Audit Log</span>
              </span>
              <span className="text-xs font-mono text-slate-400">{activityLogs.length} events</span>
            </div>
            <div className="overflow-x-auto max-h-[380px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-2.5 px-4">Action</th>
                    <th className="py-2.5 px-4">User ID</th>
                    <th className="py-2.5 px-4">Role</th>
                    <th className="py-2.5 px-4">Resource</th>
                    <th className="py-2.5 px-4">Details</th>
                    <th className="py-2.5 px-4">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {activityLogs.map((a) => (
                    <tr key={a.activity_id} className="hover:bg-slate-50">
                      <td className="py-2 px-4 font-mono font-bold text-[#2855B8]">{a.action_type}</td>
                      <td className="py-2 px-4 font-mono text-slate-700">{a.user_id}</td>
                      <td className="py-2 px-4 font-mono text-[11px]">{a.user_role}</td>
                      <td className="py-2 px-4 font-mono text-[11px] text-slate-600">
                        {a.resource_type}{a.resource_id ? ` (${a.resource_id})` : ''}
                      </td>
                      <td className="py-2 px-4 font-mono text-[10px] text-slate-500 max-w-xs truncate">
                        {JSON.stringify(a.details_json || {})}
                      </td>
                      <td className="py-2 px-4 text-slate-500 text-[11px]">{a.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          {/* User Preferences & Tenant Settings */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <form onSubmit={handleSavePreferences} className="bi-card p-5 bg-white space-y-4">
              <h3 className="text-sm font-bold text-slate-900">My Dashboard Preferences</h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block font-semibold text-slate-600 mb-1">Default Landing Tab</label>
                  <select
                    value={preferences.default_tab}
                    onChange={(e) => setPreferences({ ...preferences, default_tab: e.target.value })}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white"
                  >
                    <option value="overview">Executive Overview</option>
                    <option value="trends">Sales Trends</option>
                    <option value="products">Product Velocity</option>
                    <option value="customers">Customer RFM</option>
                    <option value="ml-dashboard">ML Analytics Hub</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-600 mb-1">Default Sort Metric</label>
                  <select
                    value={preferences.default_sort_by}
                    onChange={(e) => setPreferences({ ...preferences, default_sort_by: e.target.value })}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white"
                  >
                    <option value="net_revenue">Net Revenue</option>
                    <option value="total_quantity_sold">Units Sold</option>
                    <option value="average_selling_price">Average Selling Price</option>
                  </select>
                </div>
              </div>
              <button type="submit" className="px-4 py-2 rounded-lg bg-[#2855B8] text-white text-xs font-semibold">
                Save Preferences
              </button>
            </form>

            <form onSubmit={handleSaveTenantSettings} className="bi-card p-5 bg-white space-y-4">
              <h3 className="text-sm font-bold text-slate-900">Tenant Configuration ({tenantId})</h3>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block font-semibold text-slate-600 mb-1">Currency</label>
                  <input
                    type="text"
                    value={tenantSettings.default_currency}
                    onChange={(e) => setTenantSettings({ ...tenantSettings, default_currency: e.target.value })}
                    disabled={!isAdmin}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-600 mb-1">Timezone</label>
                  <input
                    type="text"
                    value={tenantSettings.timezone}
                    onChange={(e) => setTenantSettings({ ...tenantSettings, timezone: e.target.value })}
                    disabled={!isAdmin}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-600 mb-1">Retention (Days)</label>
                  <input
                    type="number"
                    value={tenantSettings.retention_days}
                    onChange={(e) => setTenantSettings({ ...tenantSettings, retention_days: Number(e.target.value) })}
                    disabled={!isAdmin}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-600 mb-1">Max Upload (MB)</label>
                  <input
                    type="number"
                    value={tenantSettings.max_upload_mb}
                    onChange={(e) => setTenantSettings({ ...tenantSettings, max_upload_mb: Number(e.target.value) })}
                    disabled={!isAdmin}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200"
                  />
                </div>
              </div>
              {isAdmin && (
                <button type="submit" className="px-4 py-2 rounded-lg bg-[#152747] text-white text-xs font-semibold">
                  Save Tenant Settings
                </button>
              )}
            </form>
          </div>

          {/* Admin User Registration & Directory */}
          {isAdmin && (
            <div className="bi-card p-5 bg-white space-y-4">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <UserPlus className="w-4 h-4 text-[#2855B8]" />
                <span>Register New Tenant User</span>
              </h3>
              <form onSubmit={handleRegisterUser} className="grid grid-cols-1 sm:grid-cols-5 gap-3 text-xs">
                <input
                  type="email"
                  required
                  placeholder="Email"
                  value={regEmail}
                  onChange={(e) => setRegEmail(e.target.value)}
                  className="px-3 py-2 rounded-lg border border-slate-200"
                />
                <input
                  type="text"
                  required
                  placeholder="Full Name"
                  value={regName}
                  onChange={(e) => setRegName(e.target.value)}
                  className="px-3 py-2 rounded-lg border border-slate-200"
                />
                <input
                  type="password"
                  required
                  placeholder="Strong Password (12+ chars)"
                  value={regPassword}
                  onChange={(e) => setRegPassword(e.target.value)}
                  className="px-3 py-2 rounded-lg border border-slate-200"
                />
                <select
                  value={regRole}
                  onChange={(e) => setRegRole(e.target.value as any)}
                  className="px-3 py-2 rounded-lg border border-slate-200 bg-white"
                >
                  <option value="ANALYST">ANALYST</option>
                  <option value="AUDITOR">AUDITOR</option>
                  <option value="OPERATOR">OPERATOR</option>
                  <option value="ADMIN">ADMIN</option>
                </select>
                <button type="submit" className="px-4 py-2 rounded-lg bg-[#2855B8] text-white font-semibold">
                  Create User
                </button>
              </form>

              <div className="overflow-x-auto pt-2">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold">
                    <tr>
                      <th className="py-2.5 px-4">User ID</th>
                      <th className="py-2.5 px-4">Email</th>
                      <th className="py-2.5 px-4">Full Name</th>
                      <th className="py-2.5 px-4">Role</th>
                      <th className="py-2.5 px-4">Last Login</th>
                      <th className="py-2.5 px-4 text-center">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9]">
                    {usersList.map((u) => (
                      <tr key={u.user_id} className="hover:bg-slate-50">
                        <td className="py-2 px-4 font-mono text-[#2855B8]">{u.user_id}</td>
                        <td className="py-2 px-4 font-medium">{u.email}</td>
                        <td className="py-2 px-4">{u.full_name}</td>
                        <td className="py-2 px-4 font-mono font-semibold">{u.role}</td>
                        <td className="py-2 px-4 text-slate-500 text-[11px]">{u.last_login_at || 'Never'}</td>
                        <td className="py-2 px-4 text-center">
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${u.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                            {u.is_active ? 'Active' : 'Disabled'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </AnimatedPage>
  );
};
