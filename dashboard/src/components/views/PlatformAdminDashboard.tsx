import React, { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bot,
  Brain,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  Download,
  FileSpreadsheet,
  HardDrive,
  LayoutDashboard,
  Moon,
  RefreshCw,
  Search,
  Server,
  Shield,
  Sun,
  Users,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiService, clearClientAnalyticsCache } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { useSound } from '../../context/SoundContext';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { User360Console, AdminConsoleTabId, User360TabId, ADMIN_SUBTAB_GROUPS } from '../admin/User360Console';

type AdminModuleId =
  | 'overview'
  | 'users'
  | 'datasets'
  | 'analytics'
  | 'ml'
  | 'ai'
  | 'health'
  | 'audit';

const MODULES: { id: AdminModuleId; label: string; icon: React.ReactNode }[] = [
  { id: 'overview', label: 'Overview', icon: <LayoutDashboard className="w-3.5 h-3.5" /> },
  { id: 'users', label: 'User Management', icon: <Users className="w-3.5 h-3.5" /> },
  { id: 'datasets', label: 'Dataset Explorer', icon: <FileSpreadsheet className="w-3.5 h-3.5" /> },
  { id: 'analytics', label: 'Analytics Explorer', icon: <BarChart3 className="w-3.5 h-3.5" /> },
  { id: 'ml', label: 'ML Monitoring', icon: <Brain className="w-3.5 h-3.5" /> },
  { id: 'ai', label: 'AI Monitoring', icon: <Bot className="w-3.5 h-3.5" /> },
  { id: 'health', label: 'System Health', icon: <Server className="w-3.5 h-3.5" /> },
  { id: 'audit', label: 'Audit Logs', icon: <Shield className="w-3.5 h-3.5" /> },
];

const CHART_COLORS = ['#2855B8', '#25B8BA', '#7657D6', '#10B981', '#F59E0B', '#EF4444'];

function exportRowsToCsv(filename: string, rows: Record<string, any>[]) {
  if (!rows || rows.length === 0) return;
  const headerSet = new Set<string>();
  rows.forEach((r) => {
    Object.keys(r).forEach((k) => headerSet.add(k));
  });
  const headers = Array.from(headerSet);
  const escape = (v: any) => {
    const str = v === null || v === undefined ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v);
    return `"${str.replace(/"/g, '""')}"`;
  };
  const csv = [headers.join(','), ...rows.map((r) => headers.map((h) => escape(r[h])).join(','))].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

interface PlatformAdminDashboardProps {
  activeAdminTab?: AdminConsoleTabId;
  onAdminTabChange?: (tab: AdminConsoleTabId) => void;
  onExitAdmin?: () => void;
}

export const PlatformAdminDashboard: React.FC<PlatformAdminDashboardProps> = ({
  activeAdminTab = 'command-center',
  onAdminTabChange,
  onExitAdmin,
}) => {
  const { user } = useAuth();
  const { playSound } = useSound();
  const shouldReduceMotion = useReducedMotion();

  const consoleView = activeAdminTab === 'platform-modules' ? 'legacy' : 'user360';
  const [activeModule, setActiveModule] = useState<AdminModuleId>('overview');
  const [darkTheme, setDarkTheme] = useState<boolean>(() => localStorage.getItem('retail_bi_admin_dark') === '1');
  const [autoRefreshSec, setAutoRefreshSec] = useState<number>(30);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Module Data States
  const [overview, setOverview] = useState<any>(null);
  const [health, setHealth] = useState<any>(null);

  // Users & Logs Filters + Pagination
  const [userSearch, setUserSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [tenantFilter, setTenantFilter] = useState('');
  const [usersPage, setUsersPage] = useState(1);
  const [usersData, setUsersData] = useState<any>(null);
  const [loginHistoryData, setLoginHistoryData] = useState<any>(null);
  const [userActivityData, setUserActivityData] = useState<any>(null);

  // Dataset Explorer
  const [uploadSearch, setUploadSearch] = useState('');
  const [uploadStatusFilter, setUploadStatusFilter] = useState('');
  const [uploadsPage, setUploadsPage] = useState(1);
  const [uploadsData, setUploadsData] = useState<any>(null);
  const [selectedPreview, setSelectedPreview] = useState<any>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  // Analytics Explorer
  const [analyticsTenant, setAnalyticsTenant] = useState('TENANT_DEFAULT');
  const [analyticsData, setAnalyticsData] = useState<any>(null);
  const [reportsData, setReportsData] = useState<any>(null);
  const [reportsPage, setReportsPage] = useState(1);

  // ML & AI Monitoring
  const [mlSearch, setMlSearch] = useState('');
  const [mlPage, setMlPage] = useState(1);
  const [mlAiData, setMlAiData] = useState<any>(null);

  // Audit Logs
  const [auditSearch, setAuditSearch] = useState('');
  const [auditActionFilter, setAuditActionFilter] = useState('');
  const [auditPage, setAuditPage] = useState(1);
  const [auditData, setAuditData] = useState<any>(null);

  const toggleTheme = () => {
    playSound('toggle');
    setDarkTheme((prev) => {
      const next = !prev;
      localStorage.setItem('retail_bi_admin_dark', next ? '1' : '0');
      return next;
    });
  };

  const fetchActiveModuleData = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      else setRefreshing(true);
      setError(null);
      try {
        if (activeModule === 'overview') {
          const [ov, hl] = await Promise.all([
            apiService.getPlatformAdminOverview(),
            apiService.getPlatformAdminHealth(),
          ]);
          setOverview(ov);
          setHealth(hl);
        } else if (activeModule === 'users') {
          const [u, lh, act] = await Promise.all([
            apiService.getPlatformAdminUsers({
              q: userSearch || undefined,
              role: roleFilter || undefined,
              tenant_id: tenantFilter || undefined,
              page: usersPage,
              page_size: 15,
            }),
            apiService.getPlatformAdminLoginHistory({
              q: userSearch || undefined,
              tenant_id: tenantFilter || undefined,
              page: 1,
              page_size: 15,
            }),
            apiService.getPlatformAdminActivity({
              q: userSearch || undefined,
              tenant_id: tenantFilter || undefined,
              page: 1,
              page_size: 15,
            }),
          ]);
          setUsersData(u);
          setLoginHistoryData(lh);
          setUserActivityData(act);
        } else if (activeModule === 'datasets') {
          const up = await apiService.getPlatformAdminUploads({
            q: uploadSearch || undefined,
            status: uploadStatusFilter || undefined,
            tenant_id: tenantFilter || undefined,
            page: uploadsPage,
            page_size: 15,
          });
          setUploadsData(up);
        } else if (activeModule === 'analytics') {
          const [an, rpt] = await Promise.all([
            apiService.getPlatformAdminAnalytics(analyticsTenant),
            apiService.getPlatformAdminReports({
              tenant_id: analyticsTenant === 'TENANT_DEFAULT' ? undefined : analyticsTenant,
              page: reportsPage,
              page_size: 15,
            }),
          ]);
          setAnalyticsData(an);
          setReportsData(rpt);
        } else if (activeModule === 'ml' || activeModule === 'ai') {
          const res = await apiService.getPlatformAdminMLAndAI({
            q: mlSearch || undefined,
            tenant_id: tenantFilter || undefined,
            page: mlPage,
            page_size: 15,
          });
          setMlAiData(res);
        } else if (activeModule === 'health') {
          const [hl, ov] = await Promise.all([
            apiService.getPlatformAdminHealth(),
            apiService.getPlatformAdminOverview(),
          ]);
          setHealth(hl);
          setOverview(ov);
        } else if (activeModule === 'audit') {
          const act = await apiService.getPlatformAdminActivity({
            q: auditSearch || undefined,
            action_type: auditActionFilter || undefined,
            tenant_id: tenantFilter || undefined,
            page: auditPage,
            page_size: 20,
          });
          setAuditData(act);
        }
      } catch (err: any) {
        setError(err?.response?.data?.detail || err?.message || 'Failed to load administrative telemetry.');
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [
      activeModule,
      analyticsTenant,
      auditActionFilter,
      auditPage,
      auditSearch,
      mlPage,
      mlSearch,
      reportsPage,
      roleFilter,
      tenantFilter,
      uploadSearch,
      uploadStatusFilter,
      uploadsPage,
      userSearch,
      usersPage,
    ]
  );

  useEffect(() => {
    fetchActiveModuleData(false);
  }, [fetchActiveModuleData]);

  // Mandatory 30-second automatic refresh
  useEffect(() => {
    setAutoRefreshSec(30);
    const ticker = window.setInterval(() => {
      setAutoRefreshSec((prev) => {
        if (prev <= 1) {
          fetchActiveModuleData(true);
          return 30;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(ticker);
  }, [fetchActiveModuleData]);

  const handlePreviewDataset = async (uploadId: string) => {
    playSound('click');
    setPreviewLoading(true);
    try {
      const prev = await apiService.getPlatformAdminUploadPreview(uploadId, 20);
      setSelectedPreview(prev);
    } catch (err: any) {
      setSelectedPreview({ error: err?.response?.data?.detail || 'Preview unavailable.' });
    } finally {
      setPreviewLoading(false);
    }
  };

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700' : 'bg-[#F8FAFC] border-[#E2E8F0]';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const roleChartData = overview
    ? Object.entries(overview.role_breakdown || {}).map(([name, value]) => ({ name, value }))
    : [];

  return (
    <div className={`min-h-screen p-4 sm:p-6 transition-colors ${darkTheme ? 'bg-slate-950 text-slate-100' : 'bg-[#F5F7FC] text-slate-800'}`}>
      <div className="max-w-[1600px] mx-auto space-y-5">
        {/* Top Command Header */}
        <div className={`rounded-2xl border p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 shadow-sm ${cardBg}`}>
          <div className="space-y-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-600 border border-amber-500/30 text-[10px] font-bold uppercase tracking-wider">
                Platform Owner Only
              </span>
              <span className="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-600 border border-emerald-500/30 text-[10px] font-mono font-semibold">
                MFA {user?.mfa_verified ? 'Verified' : 'Standard'}
              </span>
              <span className={`text-[11px] font-mono ${mutedText}`}>{user?.email}</span>
            </div>
            <h1 className={`text-xl font-bold tracking-tight ${headText}`}>
              Private Platform Administration Console
            </h1>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className={`px-3 py-1.5 rounded-lg border text-xs font-mono flex items-center gap-1.5 ${subBg}`}>
              <RefreshCw className={`w-3.5 h-3.5 text-[#2855B8] ${refreshing ? 'animate-spin' : ''}`} />
              <span>Auto-sync {autoRefreshSec}s</span>
            </div>

            <button
              onClick={() => {
                playSound('click');
                clearClientAnalyticsCache();
                setAutoRefreshSec(30);
                fetchActiveModuleData(true);
              }}
              className="px-3 py-1.5 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh</span>
            </button>

            <button
              onClick={toggleTheme}
              aria-label="Toggle dark/light theme"
              className={`p-2 rounded-lg border text-xs cursor-pointer ${subBg}`}
              title={darkTheme ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            >
              {darkTheme ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-600" />}
            </button>

            {onExitAdmin && (
              <button
                onClick={() => {
                  playSound('click');
                  onExitAdmin();
                }}
                className={`px-3 py-1.5 rounded-lg border text-xs font-semibold cursor-pointer ${subBg}`}
              >
                BI Workspace View
              </button>
            )}
          </div>
        </div>

        {consoleView === 'user360' ? (
          <User360Console
            darkTheme={darkTheme}
            activeTab={(activeAdminTab === 'platform-modules' ? 'command-center' : activeAdminTab) as User360TabId}
            onTabChange={onAdminTabChange}
          />
        ) : (
        <>
        {onAdminTabChange && (() => {
          const sysGroup = ADMIN_SUBTAB_GROUPS.find((g) => g.matches('platform-modules'));
          if (!sysGroup) return null;
          return (
            <div className="flex items-center gap-2 overflow-x-auto flex-wrap">
              <span className={`text-[11px] font-bold uppercase tracking-wider mr-1 ${mutedText}`}>
                {sysGroup.groupLabel}
              </span>
              <div className={`inline-flex flex-wrap items-center gap-1 p-1 rounded-xl border shadow-xs ${cardBg}`}>
                {sysGroup.items.map((sub) => (
                  <button
                    key={sub.id}
                    type="button"
                    onClick={() => {
                      playSound('droplet');
                      onAdminTabChange(sub.id);
                    }}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer whitespace-nowrap ${
                      activeAdminTab === sub.id
                        ? 'bg-[#2855B8] text-white shadow-xs'
                        : darkTheme
                        ? 'text-slate-300 hover:bg-slate-800'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {sub.label}
                  </button>
                ))}
              </div>
            </div>
          );
        })()}
        {/* 8 Module Navigation Bar */}
        <div className={`rounded-xl border p-1.5 flex items-center gap-1 overflow-x-auto ${cardBg}`}>
          {MODULES.map((m) => (
            <button
              key={m.id}
              onClick={() => {
                playSound('droplet');
                setActiveModule(m.id);
              }}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold whitespace-nowrap transition-all cursor-pointer ${
                activeModule === m.id
                  ? 'bg-[#2855B8] text-white shadow-sm'
                  : darkTheme
                  ? 'text-slate-300 hover:bg-slate-800'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              {m.icon}
              <span>{m.label}</span>
            </button>
          ))}
        </div>

        {error && <ErrorState title="Admin Telemetry Error" message={error} onRetry={() => fetchActiveModuleData(false)} />}
        {loading && <LoadingSkeleton rows={6} />}

        {!loading && !error && (
          <AnimatePresence mode="wait">
            <motion.div
              key={activeModule}
              initial={shouldReduceMotion ? false : { opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={shouldReduceMotion ? undefined : { opacity: 0, y: -6 }}
              transition={{ duration: 0.2 }}
              className="space-y-5"
            >
              {/* MODULE 1: OVERVIEW */}
              {activeModule === 'overview' && overview && (
                <div className="space-y-5">
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    {[
                      { label: 'Total Users', val: overview.stats.total_users, sub: `${overview.stats.active_users} active`, icon: <Users className="w-4 h-4 text-[#2855B8]" /> },
                      { label: 'Private Workspaces', val: overview.stats.private_workspaces, sub: `${overview.stats.active_tenants} total tenants`, icon: <Shield className="w-4 h-4 text-emerald-500" /> },
                      { label: 'Dataset Uploads', val: overview.stats.total_uploads, sub: `${overview.stats.active_uploads} active pointers`, icon: <FileSpreadsheet className="w-4 h-4 text-[#25B8BA]" /> },
                      { label: 'Storage Used (MB)', val: (overview.storage || []).reduce((s: number, a: any) => s + a.total_mb, 0), decimals: 2, sub: `${(overview.storage || []).reduce((s: number, a: any) => s + a.file_count, 0)} archived files`, icon: <HardDrive className="w-4 h-4 text-violet-500" /> },
                    ].map((k, idx) => (
                      <AnimatedCard key={idx} className={`p-4 border ${cardBg}`}>
                        <div className="flex items-center justify-between">
                          <span className={`text-xs font-semibold ${mutedText}`}>{k.label}</span>
                          {k.icon}
                        </div>
                        <div className={`text-2xl font-extrabold mt-2 ${headText}`}>
                          <AnimatedCounter value={k.val} decimals={k.decimals || 0} />
                        </div>
                        <div className={`text-[11px] mt-1 ${mutedText}`}>{k.sub}</div>
                      </AnimatedCard>
                    ))}
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                    <div className={`lg:col-span-2 rounded-2xl border p-5 ${cardBg}`}>
                      <h3 className={`text-sm font-bold mb-3 ${headText}`}>Platform Growth (Registrations, Uploads &amp; Logins)</h3>
                      <div className="h-64">
                        <AnimatedChartContainer>
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={overview.growth_series || []}>
                              <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#f1f5f9'} />
                              <XAxis dataKey="date" fontSize={11} stroke="#94a3b8" />
                              <YAxis fontSize={11} stroke="#94a3b8" />
                              <Tooltip />
                              <Legend />
                              <Area type="monotone" dataKey="logins" name="Logins" stroke="#2855B8" fill="#2855B8" fillOpacity={0.18} isAnimationActive={!shouldReduceMotion} />
                              <Area type="monotone" dataKey="users" name="New Users" stroke="#10B981" fill="#10B981" fillOpacity={0.15} isAnimationActive={!shouldReduceMotion} />
                              <Area type="monotone" dataKey="uploads" name="Uploads" stroke="#7657D6" fill="#7657D6" fillOpacity={0.15} isAnimationActive={!shouldReduceMotion} />
                            </AreaChart>
                          </ResponsiveContainer>
                        </AnimatedChartContainer>
                      </div>
                    </div>

                    <div className={`rounded-2xl border p-5 ${cardBg}`}>
                      <h3 className={`text-sm font-bold mb-3 ${headText}`}>User Role Distribution</h3>
                      <div className="h-64">
                        <AnimatedChartContainer>
                          <ResponsiveContainer width="100%" height="100%">
                            <PieChart>
                              <Pie data={roleChartData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78} isAnimationActive={!shouldReduceMotion}>
                                {roleChartData.map((_e, i) => (
                                  <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                                ))}
                              </Pie>
                              <Tooltip />
                              <Legend />
                            </PieChart>
                          </ResponsiveContainer>
                        </AnimatedChartContainer>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* MODULE 2: USER MANAGEMENT */}
              {activeModule === 'users' && usersData && (
                <div className="space-y-5">
                  <div className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="relative">
                        <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                        <input
                          value={userSearch}
                          onChange={(e) => { setUsersPage(1); setUserSearch(e.target.value); }}
                          placeholder="Search email, name, user ID..."
                          className={`pl-8 pr-3 py-1.5 rounded-lg border text-xs ${subBg}`}
                        />
                      </div>
                      <select
                        value={roleFilter}
                        onChange={(e) => { setUsersPage(1); setRoleFilter(e.target.value); }}
                        className={`px-3 py-1.5 rounded-lg border text-xs ${subBg}`}
                      >
                        <option value="">All Roles</option>
                        <option value="ADMIN">ADMIN</option>
                        <option value="OPERATOR">OPERATOR</option>
                        <option value="ANALYST">ANALYST</option>
                        <option value="AUDITOR">AUDITOR</option>
                      </select>
                      {tenantFilter && (
                        <button onClick={() => setTenantFilter('')} className="px-2.5 py-1 rounded-lg bg-blue-500/15 text-[#2855B8] text-xs font-semibold">
                          Clear Tenant: {tenantFilter} ×
                        </button>
                      )}
                    </div>
                    <button
                      onClick={() => exportRowsToCsv('platform_users.csv', usersData.items)}
                      className="px-3 py-1.5 rounded-lg bg-[#2855B8] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" /> Export CSV
                    </button>
                  </div>

                  <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className={subBg}>
                          <tr>
                            <th className="py-3 px-4">Email</th>
                            <th className="py-3 px-4">Name</th>
                            <th className="py-3 px-4">Workspace / Tenant</th>
                            <th className="py-3 px-4">Role</th>
                            <th className="py-3 px-4">Last Login</th>
                            <th className="py-3 px-4">Drill-Down</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200/20">
                          {(usersData.items || []).map((u: any) => (
                            <tr key={u.user_id} className="hover:bg-blue-500/5">
                              <td className="py-2.5 px-4 font-mono font-semibold">{u.email}</td>
                              <td className="py-2.5 px-4">{u.full_name}</td>
                              <td className="py-2.5 px-4 font-mono text-[#2855B8]">{u.tenant_id}</td>
                              <td className="py-2.5 px-4 font-mono">{u.user_role}</td>
                              <td className={`py-2.5 px-4 font-mono text-[11px] ${mutedText}`}>{u.last_login_at || 'Never'}</td>
                              <td className="py-2.5 px-4">
                                <button
                                  onClick={() => { setAnalyticsTenant(u.tenant_id); setActiveModule('analytics'); }}
                                  className="text-xs font-semibold text-[#2855B8] hover:underline cursor-pointer"
                                >
                                  Inspect Analytics →
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <div className="p-3 border-t border-slate-200/20 flex items-center justify-between text-xs">
                      <span className={mutedText}>Total: {usersData.total_count} users</span>
                      <div className="flex items-center gap-2">
                        <button disabled={usersPage <= 1} onClick={() => setUsersPage((p) => p - 1)} className="p-1 rounded border disabled:opacity-40"><ChevronLeft className="w-4 h-4" /></button>
                        <span className="font-mono">Page {usersPage}</span>
                        <button disabled={usersPage * 15 >= usersData.total_count} onClick={() => setUsersPage((p) => p + 1)} className="p-1 rounded border disabled:opacity-40"><ChevronRight className="w-4 h-4" /></button>
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <div className={`rounded-2xl border p-4 ${cardBg}`}>
                      <h3 className={`text-sm font-bold mb-3 ${headText}`}>Recent Login History</h3>
                      <div className="space-y-2 max-h-64 overflow-y-auto text-xs">
                        {(loginHistoryData?.items || []).map((l: any) => (
                          <div key={l.login_id} className={`p-2.5 rounded-lg border flex justify-between ${subBg}`}>
                            <div>
                              <div className="font-mono font-semibold">{l.email}</div>
                              <div className={mutedText}>{l.tenant_id} · IP {l.ip_address || 'N/A'}</div>
                            </div>
                            <div className="text-right">
                              <span className={`font-bold ${l.login_status === 'SUCCESS' ? 'text-emerald-500' : 'text-red-500'}`}>{l.login_status}</span>
                              <div className={`text-[10px] font-mono ${mutedText}`}>{l.logged_at}</div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className={`rounded-2xl border p-4 ${cardBg}`}>
                      <h3 className={`text-sm font-bold mb-3 ${headText}`}>Recent User Activity</h3>
                      <div className="space-y-2 max-h-64 overflow-y-auto text-xs">
                        {(userActivityData?.items || []).map((a: any) => (
                          <div key={a.activity_id} className={`p-2.5 rounded-lg border flex justify-between ${subBg}`}>
                            <div>
                              <div className="font-mono font-semibold text-[#2855B8]">{a.action_type}</div>
                              <div className={mutedText}>{a.tenant_id} · {a.user_id}</div>
                            </div>
                            <div className={`text-[10px] font-mono ${mutedText}`}>{a.created_at}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* MODULE 3: DATASET EXPLORER */}
              {activeModule === 'datasets' && uploadsData && (
                <div className="space-y-5">
                  <div className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="relative">
                        <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                        <input
                          value={uploadSearch}
                          onChange={(e) => { setUploadsPage(1); setUploadSearch(e.target.value); }}
                          placeholder="Search filename, upload ID, tenant..."
                          className={`pl-8 pr-3 py-1.5 rounded-lg border text-xs ${subBg}`}
                        />
                      </div>
                      <select
                        value={uploadStatusFilter}
                        onChange={(e) => { setUploadsPage(1); setUploadStatusFilter(e.target.value); }}
                        className={`px-3 py-1.5 rounded-lg border text-xs ${subBg}`}
                      >
                        <option value="">All Statuses</option>
                        <option value="ACTIVE">ACTIVE</option>
                        <option value="PREPARED">PREPARED</option>
                        <option value="SUPERSEDED">SUPERSEDED</option>
                      </select>
                    </div>
                    <button
                      onClick={() => exportRowsToCsv('platform_uploads.csv', uploadsData.items)}
                      className="px-3 py-1.5 rounded-lg bg-[#2855B8] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" /> Export CSV
                    </button>
                  </div>

                  <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className={subBg}>
                          <tr>
                            <th className="py-3 px-4">File Name</th>
                            <th className="py-3 px-4">Tenant / Uploader</th>
                            <th className="py-3 px-4 text-right">Size</th>
                            <th className="py-3 px-4 text-right">Rows / Cols</th>
                            <th className="py-3 px-4">Status</th>
                            <th className="py-3 px-4">Preview</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200/20">
                          {(uploadsData.items || []).map((u: any) => (
                            <tr key={u.upload_id} className="hover:bg-blue-500/5">
                              <td className="py-2.5 px-4">
                                <div className="font-semibold">{u.file_name || u.upload_id}</div>
                                <div className={`text-[10px] font-mono ${mutedText}`}>{u.upload_id} · {u.created_at}</div>
                              </td>
                              <td className="py-2.5 px-4 font-mono">
                                <div>{u.tenant_id}</div>
                                <div className={`text-[10px] ${mutedText}`}>{u.uploaded_by_user || 'system'}</div>
                              </td>
                              <td className="py-2.5 px-4 text-right font-mono">{u.file_size_bytes ? `${(u.file_size_bytes / 1024).toFixed(1)} KB` : '—'}</td>
                              <td className="py-2.5 px-4 text-right font-mono">{u.staged_record_count.toLocaleString()} / {u.column_count ?? '—'}</td>
                              <td className="py-2.5 px-4 font-mono font-bold text-[#25B8BA]">{u.status}</td>
                              <td className="py-2.5 px-4">
                                {u.archive_available ? (
                                  <button onClick={() => handlePreviewDataset(u.upload_id)} className="text-xs font-semibold text-[#2855B8] hover:underline cursor-pointer">
                                    Schema &amp; Preview
                                  </button>
                                ) : (
                                  <span className={mutedText}>Not archived</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {previewLoading && <LoadingSkeleton rows={3} />}
                  {selectedPreview && !previewLoading && (
                    <div className={`rounded-2xl border p-5 space-y-4 ${cardBg}`}>
                      <div className="flex items-center justify-between">
                        <h3 className={`text-sm font-bold ${headText}`}>
                          Schema &amp; Preview: {selectedPreview.file_name} ({selectedPreview.tenant_id})
                        </h3>
                        <button onClick={() => setSelectedPreview(null)} className="text-xs text-slate-400 hover:text-slate-600">Close</button>
                      </div>
                      {selectedPreview.error ? (
                        <div className="text-xs text-red-500">{selectedPreview.error}</div>
                      ) : (
                        <>
                          <div className="flex flex-wrap gap-2">
                            {(selectedPreview.schema_fields || []).map((sf: any) => (
                              <span key={sf.column} className={`px-2.5 py-1 rounded-lg border text-[11px] font-mono ${subBg}`}>
                                <strong>{sf.column}</strong>: {sf.inferred_type}
                              </span>
                            ))}
                          </div>
                          <div className="overflow-x-auto max-h-72">
                            <table className="w-full text-left text-[11px] font-mono">
                              <thead className={subBg}>
                                <tr>
                                  {(selectedPreview.columns || []).map((c: string) => (
                                    <th key={c} className="py-2 px-3">{c}</th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-200/20">
                                {(selectedPreview.preview_rows || []).map((row: any, rIdx: number) => (
                                  <tr key={rIdx}>
                                    {(selectedPreview.columns || []).map((c: string) => (
                                      <td key={c} className="py-1.5 px-3 truncate max-w-[180px]">{row[c] ?? ''}</td>
                                    ))}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* MODULE 4: ANALYTICS EXPLORER */}
              {activeModule === 'analytics' && analyticsData && (
                <div className="space-y-5">
                  <div className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
                    <div className="flex items-center gap-3">
                      <span className="text-xs font-bold">Inspect Workspace / Tenant:</span>
                      <select
                        value={analyticsTenant}
                        onChange={(e) => { setReportsPage(1); setAnalyticsTenant(e.target.value); }}
                        className={`px-3 py-1.5 rounded-lg border text-xs font-mono ${subBg}`}
                      >
                        {(analyticsData.available_tenants || []).map((t: any) => (
                          <option key={t.tenant_id} value={t.tenant_id}>{t.tenant_id} — {t.tenant_name}</option>
                        ))}
                      </select>
                    </div>
                    <div className={`text-xs font-mono ${mutedText}`}>
                      Lineage: {analyticsData.dataset_lineage ? `${analyticsData.dataset_lineage.active_upload_id} (Token #${analyticsData.dataset_lineage.active_fencing_token})` : 'No active dataset'}
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <div className={`rounded-2xl border p-5 ${cardBg}`}>
                      <h3 className={`text-sm font-bold mb-3 ${headText}`}>Monthly Net Revenue ({analyticsData.base_currency})</h3>
                      <div className="h-64">
                        <AnimatedChartContainer chartKey={analyticsTenant}>
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={analyticsData.monthly_trends || []}>
                              <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#f1f5f9'} />
                              <XAxis dataKey="period" fontSize={11} stroke="#94a3b8" />
                              <YAxis fontSize={11} stroke="#94a3b8" />
                              <Tooltip />
                              <Area type="monotone" dataKey="net_revenue" stroke="#2855B8" fill="#2855B8" fillOpacity={0.2} isAnimationActive={!shouldReduceMotion} />
                            </AreaChart>
                          </ResponsiveContainer>
                        </AnimatedChartContainer>
                      </div>
                    </div>

                    <div className={`rounded-2xl border p-5 ${cardBg}`}>
                      <h3 className={`text-sm font-bold mb-3 ${headText}`}>Top Markets by Net Revenue</h3>
                      <div className="h-64">
                        <AnimatedChartContainer chartKey={`geo-${analyticsTenant}`}>
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={analyticsData.top_countries || []}>
                              <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#f1f5f9'} />
                              <XAxis dataKey="country" fontSize={11} stroke="#94a3b8" />
                              <YAxis fontSize={11} stroke="#94a3b8" />
                              <Tooltip />
                              <Bar dataKey="net_revenue" fill="#25B8BA" radius={[4, 4, 0, 0]} isAnimationActive={!shouldReduceMotion} />
                            </BarChart>
                          </ResponsiveContainer>
                        </AnimatedChartContainer>
                      </div>
                    </div>
                  </div>

                  <div className={`rounded-2xl border p-4 ${cardBg}`}>
                    <div className="flex items-center justify-between mb-3">
                      <h3 className={`text-sm font-bold ${headText}`}>Saved Customer Reports ({reportsData?.total_count || 0})</h3>
                      <button
                        onClick={() => exportRowsToCsv('saved_reports.csv', reportsData?.items || [])}
                        className="px-3 py-1 rounded-lg bg-[#2855B8] text-white text-xs font-semibold flex items-center gap-1 cursor-pointer"
                      >
                        <Download className="w-3.5 h-3.5" /> Export
                      </button>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className={subBg}>
                          <tr>
                            <th className="py-2.5 px-3">Report ID</th>
                            <th className="py-2.5 px-3">Title</th>
                            <th className="py-2.5 px-3">Tenant</th>
                            <th className="py-2.5 px-3">Dataset Lineage</th>
                            <th className="py-2.5 px-3">Generated At</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200/20">
                          {(reportsData?.items || []).map((r: any) => (
                            <tr key={r.report_id}>
                              <td className="py-2 px-3 font-mono font-semibold text-[#2855B8]">{r.report_id}</td>
                              <td className="py-2 px-3">{r.report_title}</td>
                              <td className="py-2 px-3 font-mono">{r.tenant_id}</td>
                              <td className="py-2 px-3 font-mono">{r.active_upload_id || '—'}</td>
                              <td className={`py-2 px-3 font-mono ${mutedText}`}>{r.generated_at}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}

              {/* MODULE 5: ML MONITORING */}
              {activeModule === 'ml' && mlAiData && (
                <div className="space-y-5">
                  <div className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
                    <div className="relative">
                      <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        value={mlSearch}
                        onChange={(e) => { setMlPage(1); setMlSearch(e.target.value); }}
                        placeholder="Filter predictions by model or ID..."
                        className={`pl-8 pr-3 py-1.5 rounded-lg border text-xs ${subBg}`}
                      />
                    </div>
                    <button
                      onClick={() => exportRowsToCsv('ml_models_registry.csv', mlAiData.models || [])}
                      className="px-3 py-1.5 rounded-lg bg-[#2855B8] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" /> Export Models
                    </button>
                  </div>

                  <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className={subBg}>
                          <tr>
                            <th className="py-3 px-4">Version ID</th>
                            <th className="py-3 px-4">Domain</th>
                            <th className="py-3 px-4">Algorithm</th>
                            <th className="py-3 px-4">Status</th>
                            <th className="py-3 px-4">Evaluation Metrics</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200/20">
                          {(mlAiData.models || []).map((m: any) => (
                            <tr key={m.model_version_id}>
                              <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{m.model_version_id}</td>
                              <td className="py-2.5 px-4 font-semibold">{m.model_name}</td>
                              <td className="py-2.5 px-4">{m.algorithm}</td>
                              <td className="py-2.5 px-4">
                                <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${m.is_active ? 'bg-emerald-500/15 text-emerald-500' : 'bg-slate-500/15 text-slate-400'}`}>
                                  {m.is_active ? 'ACTIVE' : m.training_status}
                                </span>
                              </td>
                              <td className="py-2.5 px-4 font-mono text-[11px] max-w-md truncate">
                                {JSON.stringify(m.evaluation_metrics_json || {})}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  <div className={`rounded-2xl border p-4 ${cardBg}`}>
                    <h3 className={`text-sm font-bold mb-3 ${headText}`}>Recent ML Predictions ({mlAiData.predictions_total})</h3>
                    <div className="space-y-2 max-h-64 overflow-y-auto text-xs">
                      {(mlAiData.predictions || []).map((p: any) => (
                        <div key={p.prediction_id} className={`p-2.5 rounded-lg border flex justify-between ${subBg}`}>
                          <div>
                            <span className="font-mono font-bold text-[#2855B8]">{p.prediction_type}</span>
                            <span className={`ml-2 font-mono ${mutedText}`}>{p.model_version_id} · {p.tenant_id}</span>
                          </div>
                          <div className="font-mono">{p.latency_ms ? `${p.latency_ms.toFixed(1)}ms` : '—'} · {p.created_at}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* MODULE 6: AI MONITORING */}
              {activeModule === 'ai' && mlAiData && (
                <div className="space-y-5">
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    {[
                      { label: 'Total AI Events', val: mlAiData.ai_workflows_total },
                      { label: 'Assistant Q&A', val: (mlAiData.ai_workflows || []).filter((w: any) => w.action_type.includes('ASK')).length },
                      { label: 'Anomaly Scans / RCA', val: (mlAiData.ai_workflows || []).filter((w: any) => w.action_type.includes('ANOMAL')).length },
                      { label: 'Workflow Approvals', val: (mlAiData.ai_workflows || []).filter((w: any) => w.action_type.includes('WORKFLOW') || w.action_type.includes('DECISION')).length },
                    ].map((card, i) => (
                      <AnimatedCard key={i} className={`p-4 border ${cardBg}`}>
                        <div className={`text-xs font-semibold ${mutedText}`}>{card.label}</div>
                        <div className={`text-2xl font-extrabold mt-2 ${headText}`}><AnimatedCounter value={card.val} /></div>
                      </AnimatedCard>
                    ))}
                  </div>

                  <div className={`rounded-2xl border p-4 ${cardBg}`}>
                    <div className="flex items-center justify-between mb-3">
                      <h3 className={`text-sm font-bold ${headText}`}>Agentic AI Activity, Recommendations &amp; Human Approvals</h3>
                      <button
                        onClick={() => exportRowsToCsv('ai_monitoring.csv', mlAiData.ai_workflows || [])}
                        className="px-3 py-1 rounded-lg bg-[#2855B8] text-white text-xs font-semibold flex items-center gap-1 cursor-pointer"
                      >
                        <Download className="w-3.5 h-3.5" /> Export
                      </button>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className={subBg}>
                          <tr>
                            <th className="py-2.5 px-3">Timestamp</th>
                            <th className="py-2.5 px-3">Tenant</th>
                            <th className="py-2.5 px-3">Event Type</th>
                            <th className="py-2.5 px-3">User</th>
                            <th className="py-2.5 px-3">Details (Sanitized)</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200/20">
                          {(mlAiData.ai_workflows || []).map((w: any) => (
                            <tr key={w.activity_id}>
                              <td className={`py-2 px-3 font-mono ${mutedText}`}>{w.created_at}</td>
                              <td className="py-2 px-3 font-mono">{w.tenant_id}</td>
                              <td className="py-2 px-3 font-mono font-semibold text-[#7657D6]">{w.action_type}</td>
                              <td className="py-2 px-3 font-mono">{w.user_id}</td>
                              <td className="py-2 px-3 font-mono text-[11px] max-w-md truncate">{JSON.stringify(w.details_json || {})}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}

              {/* MODULE 7: SYSTEM HEALTH */}
              {activeModule === 'health' && health && (
                <div className="space-y-5">
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    <AnimatedCard className={`p-4 border ${cardBg}`}>
                      <div className={`text-xs font-semibold flex items-center justify-between ${mutedText}`}>
                        <span>MySQL 8.4 Status</span> <Database className="w-4 h-4 text-emerald-500" />
                      </div>
                      <div className="text-xl font-bold text-emerald-500 mt-2 uppercase">{health.database.status}</div>
                      <div className={`text-[11px] mt-1 font-mono ${mutedText}`}>Pool {health.database.checked_out}/{health.database.pool_size} active</div>
                    </AnimatedCard>

                    <AnimatedCard className={`p-4 border ${cardBg}`}>
                      <div className={`text-xs font-semibold flex items-center justify-between ${mutedText}`}>
                        <span>Avg API Latency</span> <Activity className="w-4 h-4 text-[#2855B8]" />
                      </div>
                      <div className={`text-2xl font-bold mt-2 ${headText}`}><AnimatedCounter value={health.api_metrics.avg_latency_ms} suffix=" ms" decimals={2} /></div>
                      <div className={`text-[11px] mt-1 font-mono ${mutedText}`}>P95: {health.api_metrics.p95_latency_ms} ms</div>
                    </AnimatedCard>

                    <AnimatedCard className={`p-4 border ${cardBg}`}>
                      <div className={`text-xs font-semibold flex items-center justify-between ${mutedText}`}>
                        <span>Tracked Requests</span> <Cpu className="w-4 h-4 text-[#25B8BA]" />
                      </div>
                      <div className={`text-2xl font-bold mt-2 ${headText}`}><AnimatedCounter value={health.api_metrics.total_requests} /></div>
                      <div className={`text-[11px] mt-1 font-mono ${mutedText}`}>4xx: {health.api_metrics.error_4xx_count} | 5xx: {health.api_metrics.error_5xx_count}</div>
                    </AnimatedCard>

                    <AnimatedCard className={`p-4 border ${cardBg}`}>
                      <div className={`text-xs font-semibold flex items-center justify-between ${mutedText}`}>
                        <span>Disk Storage</span> <HardDrive className="w-4 h-4 text-violet-500" />
                      </div>
                      <div className={`text-2xl font-bold mt-2 ${headText}`}>
                        <AnimatedCounter value={(health.storage || []).reduce((s: number, a: any) => s + a.total_mb, 0)} suffix=" MB" decimals={2} />
                      </div>
                      <div className={`text-[11px] mt-1 font-mono ${mutedText}`}>uploads / reports / models</div>
                    </AnimatedCard>
                  </div>

                  <div className={`rounded-2xl border p-4 ${cardBg}`}>
                    <h3 className={`text-sm font-bold mb-3 flex items-center gap-2 ${headText}`}>
                      <AlertTriangle className="w-4 h-4 text-amber-500" /> Recent HTTP 4xx / 5xx Events
                    </h3>
                    {(health.api_metrics.recent_errors || []).length === 0 ? (
                      <div className={`text-xs ${mutedText}`}>Zero API errors recorded in current runtime window.</div>
                    ) : (
                      <div className="space-y-2 text-xs font-mono">
                        {health.api_metrics.recent_errors.map((errItem: any, idx: number) => (
                          <div key={idx} className={`p-2.5 rounded-lg border flex justify-between ${subBg}`}>
                            <span>[{errItem.status_code}] {errItem.method} {errItem.path}</span>
                            <span className={mutedText}>{errItem.latency_ms}ms · {errItem.timestamp}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* MODULE 8: AUDIT LOGS */}
              {activeModule === 'audit' && auditData && (
                <div className="space-y-5">
                  <div className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="relative">
                        <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                        <input
                          value={auditSearch}
                          onChange={(e) => { setAuditPage(1); setAuditSearch(e.target.value); }}
                          placeholder="Search user, action, resource..."
                          className={`pl-8 pr-3 py-1.5 rounded-lg border text-xs ${subBg}`}
                        />
                      </div>
                      <input
                        value={auditActionFilter}
                        onChange={(e) => { setAuditPage(1); setAuditActionFilter(e.target.value); }}
                        placeholder="Action type (e.g. ADMIN_PORTAL_LOGIN)"
                        className={`px-3 py-1.5 rounded-lg border text-xs ${subBg}`}
                      />
                    </div>
                    <button
                      onClick={() => exportRowsToCsv('platform_audit_logs.csv', auditData.items || [])}
                      className="px-3 py-1.5 rounded-lg bg-[#2855B8] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" /> Export Audit CSV
                    </button>
                  </div>

                  <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className={subBg}>
                          <tr>
                            <th className="py-3 px-4">Timestamp</th>
                            <th className="py-3 px-4">Tenant</th>
                            <th className="py-3 px-4">Actor / Role</th>
                            <th className="py-3 px-4">Action</th>
                            <th className="py-3 px-4">Details (Masked)</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200/20">
                          {(auditData.items || []).map((log: any) => (
                            <tr key={log.activity_id} className="hover:bg-blue-500/5">
                              <td className={`py-2.5 px-4 font-mono ${mutedText}`}>{log.created_at}</td>
                              <td className="py-2.5 px-4 font-mono">{log.tenant_id}</td>
                              <td className="py-2.5 px-4 font-mono">{log.user_id} ({log.user_role})</td>
                              <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{log.action_type}</td>
                              <td className="py-2.5 px-4 font-mono text-[11px] max-w-md truncate">{JSON.stringify(log.details_json || {})}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <div className="p-3 border-t border-slate-200/20 flex items-center justify-between text-xs">
                      <span className={mutedText}>Total: {auditData.total_count} events</span>
                      <div className="flex items-center gap-2">
                        <button disabled={auditPage <= 1} onClick={() => setAuditPage((p) => p - 1)} className="p-1 rounded border disabled:opacity-40"><ChevronLeft className="w-4 h-4" /></button>
                        <span className="font-mono">Page {auditPage}</span>
                        <button disabled={auditPage * 20 >= auditData.total_count} onClick={() => setAuditPage((p) => p + 1)} className="p-1 rounded border disabled:opacity-40"><ChevronRight className="w-4 h-4" /></button>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </motion.div>
          </AnimatePresence>
        )}
        </>
        )}
      </div>
    </div>
  );
};
