import React, { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  Activity,
  BarChart3,
  Clock,
  Database,
  Eye,
  FileSpreadsheet,
  KeyRound,
  RefreshCw,
  Search,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  adminUser360Api,
  AdminUser360ListItem,
  AdminUser360OverviewResponse,
} from '../../api/adminUser360';
import { useSound } from '../../context/SoundContext';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { prefetchAdminTab } from '../../utils/prefetchTabs';
import { useChartAnimationProps } from '../../utils/chartAnimation';

const User360Drawer = lazy(() => import('./User360Drawer').then((m) => ({ default: m.User360Drawer })));
const SessionsTab = lazy(() => import('./SessionsTab').then((m) => ({ default: m.SessionsTab })));
const DatasetVaultTab = lazy(() => import('./DatasetVaultTab').then((m) => ({ default: m.DatasetVaultTab })));
const BiOutputReplayTab = lazy(() => import('./BiOutputReplayTab').then((m) => ({ default: m.BiOutputReplayTab })));
const ActivityAnalyticsTab = lazy(() => import('./ActivityAnalyticsTab').then((m) => ({ default: m.ActivityAnalyticsTab })));
const DataQualityAlertsTab = lazy(() => import('./DataQualityAlertsTab').then((m) => ({ default: m.DataQualityAlertsTab })));
const SystemGovernanceTab = lazy(() => import('./SystemGovernanceTab').then((m) => ({ default: m.SystemGovernanceTab })));
const AlertsCenterTab = lazy(() => import('./AlertsCenterTab').then((m) => ({ default: m.AlertsCenterTab })));
const ApiMetricsTab = lazy(() => import('./ApiMetricsTab').then((m) => ({ default: m.ApiMetricsTab })));
const QuotasTab = lazy(() => import('./QuotasTab').then((m) => ({ default: m.QuotasTab })));
const AnnouncementsTab = lazy(() => import('./AnnouncementsTab').then((m) => ({ default: m.AnnouncementsTab })));
const ScheduledDigestsTab = lazy(() => import('./ScheduledDigestsTab').then((m) => ({ default: m.ScheduledDigestsTab })));
const DataLineageTab = lazy(() => import('./DataLineageTab').then((m) => ({ default: m.DataLineageTab })));

export type User360TabId =
  | 'command-center'
  | 'users-360'
  | 'sessions-auth'
  | 'dataset-vault'
  | 'bi-output-replay'
  | 'activity-analytics'
  | 'data-quality-alerts'
  | 'system-governance'
  | 'api-metrics'
  | 'alerts-center'
  | 'quotas-access'
  | 'announcements'
  | 'scheduled-digests'
  | 'data-lineage';

export type AdminConsoleTabId = User360TabId | 'platform-modules';

export const ADMIN_SUBTAB_GROUPS: {
  groupLabel: string;
  matches: (tab: AdminConsoleTabId) => boolean;
  items: { id: AdminConsoleTabId; label: string }[];
}[] = [
  {
    groupLabel: 'Users & Activity',
    matches: (t) => t === 'users-360' || t === 'sessions-auth' || t === 'activity-analytics',
    items: [
      { id: 'users-360', label: 'Users 360°' },
      { id: 'sessions-auth', label: 'Global Sessions' },
      { id: 'activity-analytics', label: 'Activity & Actions' },
    ],
  },
  {
    groupLabel: 'Datasets & Lineage',
    matches: (t) => t === 'dataset-vault' || t === 'bi-output-replay' || t === 'data-lineage',
    items: [
      { id: 'dataset-vault', label: 'Dataset Vault' },
      { id: 'bi-output-replay', label: 'BI Output Replay' },
      { id: 'data-lineage', label: 'Data Lineage' },
    ],
  },
  {
    groupLabel: 'Alerts & Quality',
    matches: (t) => t === 'alerts-center' || t === 'data-quality-alerts',
    items: [
      { id: 'alerts-center', label: 'Alerts Center' },
      { id: 'data-quality-alerts', label: 'Quarantine Watchlist' },
    ],
  },
  {
    groupLabel: 'Access & Quotas',
    matches: (t) => t === 'system-governance' || t === 'quotas-access',
    items: [
      { id: 'system-governance', label: 'Admin Access & Audit' },
      { id: 'quotas-access', label: 'User Quotas & Suspend' },
    ],
  },
  {
    groupLabel: 'System & Comms',
    matches: (t) =>
      t === 'api-metrics' || t === 'announcements' || t === 'scheduled-digests' || t === 'platform-modules',
    items: [
      { id: 'api-metrics', label: 'API Metrics' },
      { id: 'announcements', label: 'Announcements' },
      { id: 'scheduled-digests', label: 'Scheduled Digests' },
      { id: 'platform-modules', label: 'Legacy Platform Modules' },
    ],
  },
];

const TAB_META: Record<User360TabId, { title: string; subtitle: string }> = {
  'command-center': {
    title: 'Command Center',
    subtitle: 'Real-time platform users, active sessions, dataset snapshots, and engagement telemetry',
  },
  'users-360': {
    title: 'Users 360°',
    subtitle: 'Deduplicated user directory with session counts, dataset snapshots, and drill-down inspector',
  },
  'sessions-auth': {
    title: 'Sessions & Auth',
    subtitle: 'Cross-user sign-in and sign-out timeline with session duration and IP prefix audit',
  },
  'dataset-vault': {
    title: 'Dataset Vault',
    subtitle: 'All uploaded datasets across workspaces with raw, Silver, quarantine counts, and revenue',
  },
  'bi-output-replay': {
    title: 'BI Output Replay',
    subtitle: 'Inspect the exact KPIs, charts, schema, and sample rows generated for any user dataset',
  },
  'activity-analytics': {
    title: 'Activity Analytics',
    subtitle: 'Aggregated tab/sub-tab open counts and top engaged users leaderboard',
  },
  'data-quality-alerts': {
    title: 'Data Quality & Alerts',
    subtitle: 'Datasets with quarantined records sorted by anomaly severity',
  },
  'system-governance': {
    title: 'System & Governance',
    subtitle: 'Database health, pool/cache metrics, delegated admin access grants, and audit log',
  },
  'api-metrics': {
    title: 'API Metrics',
    subtitle: 'Hourly endpoint traffic, 4xx/5xx error counts, and average/max latency across routes',
  },
  'alerts-center': {
    title: 'Alerts Center',
    subtitle: 'Create, acknowledge, and resolve operational, security, and data-quality alerts',
  },
  'quotas-access': {
    title: 'Quotas & Access',
    subtitle: 'Manage per-user dataset/storage/AI limits and workspace suspension status',
  },
  'announcements': {
    title: 'Announcements',
    subtitle: 'Publish and toggle platform-wide banners visible inside customer BI workspaces',
  },
  'scheduled-digests': {
    title: 'Scheduled Digests',
    subtitle: 'Configure automated EXECUTIVE_BI and ADMIN_OPS report digests and run on demand',
  },
  'data-lineage': {
    title: 'Data Lineage',
    subtitle: 'Interactive end-to-end medallion, telemetry, ML, and Parquet lakehouse pipeline graph',
  },
};

interface User360ConsoleProps {
  darkTheme: boolean;
  activeTab: User360TabId;
  onTabChange?: (tab: AdminConsoleTabId) => void;
}

export const User360Console: React.FC<User360ConsoleProps> = ({ darkTheme, activeTab, onTabChange }) => {
  const { playSound } = useSound();
  const shouldReduceMotion = useReducedMotion();
  const chartAnim = useChartAnimationProps();

  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<number | null>(null);
  const [nowTick, setNowTick] = useState<number>(() => Date.now());
  const inFlightRef = useRef<boolean>(false);

  // Command Center state
  const [overview, setOverview] = useState<AdminUser360OverviewResponse | null>(null);

  // Users 360° directory state
  const [users, setUsers] = useState<AdminUser360ListItem[]>([]);
  const [usersTotal, setUsersTotal] = useState<number>(0);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [regionFilter, setRegionFilter] = useState<string>('');
  const [onlineOnly, setOnlineOnly] = useState<boolean>(false);
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const loadTab = useCallback(
    async (background: boolean = false) => {
      if (inFlightRef.current) return;
      inFlightRef.current = true;
      const hasCachedData =
        (activeTab === 'command-center' && overview !== null) ||
        (activeTab === 'users-360' && users.length > 0);

      if (!background && !hasCachedData) {
        setLoading(true);
      } else {
        setRefreshing(true);
      }
      if (!background) setError(null);

      try {
        if (activeTab === 'command-center') {
          const ov = await adminUser360Api.getOverview();
          setOverview(ov);
          setLastSyncedAt(Date.now());
          setError(null);
        } else if (activeTab === 'users-360') {
          const res = await adminUser360Api.listUsers({
            search: searchQuery || undefined,
            region: regionFilter || undefined,
            online_only: onlineOnly,
            limit: 50,
            offset: 0,
          });
          setUsers(res.items);
          setUsersTotal(res.total_count);
          setLastSyncedAt(Date.now());
          setError(null);
        }
      } catch (err: any) {
        if (!hasCachedData || !background) {
          setError(err?.response?.data?.detail || err?.message || 'Failed to load User 360° telemetry.');
        }
      } finally {
        inFlightRef.current = false;
        setLoading(false);
        setRefreshing(false);
      }
    },
    [activeTab, onlineOnly, overview, regionFilter, searchQuery, users.length]
  );

  useEffect(() => {
    void loadTab(false);
  }, [activeTab, onlineOnly, regionFilter, searchQuery]);

  // Live visibility-aware 3s polling (pauses automatically in background tabs, skips overlapping requests)
  useEffect(() => {
    if (activeTab !== 'command-center' && activeTab !== 'users-360') return;
    const intervalId = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void loadTab(true);
      }
    }, 3_000);
    return () => window.clearInterval(intervalId);
  }, [activeTab, loadTab]);

  useEffect(() => {
    if (!lastSyncedAt) return;
    const tickId = window.setInterval(() => setNowTick(Date.now()), 1000);
    return () => window.clearInterval(tickId);
  }, [lastSyncedAt]);

  const syncLabel = (() => {
    if (!lastSyncedAt) return 'Connecting...';
    const secs = Math.max(0, Math.floor((nowTick - lastSyncedAt) / 1000));
    return secs <= 1 ? 'Just now' : `Synced ${secs}s ago`;
  })();

  const topTabsChartData = (overview?.top_tabs || []).map((t) => ({
    name: t.subtab_key ? `${t.tab_key}:${t.subtab_key}` : t.tab_key,
    opens: t.total_opens,
    users: t.unique_users,
  }));

  const meta = TAB_META[activeTab];
  const activeGroup = ADMIN_SUBTAB_GROUPS.find((g) => g.matches(activeTab));

  return (
    <div className="space-y-5">
      {/* Horizontal Admin Sub-Tab Pill Bar */}
      {activeGroup && onTabChange && (
        <div className="flex items-center gap-2 overflow-x-auto flex-wrap">
          <span className={`text-[11px] font-bold uppercase tracking-wider mr-1 ${mutedText}`}>
            {activeGroup.groupLabel}
          </span>
          <div className={`inline-flex flex-wrap items-center gap-1 p-1 rounded-xl border shadow-xs ${cardBg}`}>
            {activeGroup.items.map((sub) => {
              const isSubActive = activeTab === sub.id;
              return (
                <button
                  key={sub.id}
                  type="button"
                  onMouseEnter={() => prefetchAdminTab(sub.id)}
                  onFocus={() => prefetchAdminTab(sub.id)}
                  onClick={() => {
                    playSound('droplet');
                    onTabChange(sub.id);
                  }}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer whitespace-nowrap ${
                    isSubActive
                      ? 'bg-[#2855B8] text-white shadow-xs'
                      : darkTheme
                      ? 'text-slate-300 hover:bg-slate-800'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {sub.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Clean Page Title, Subtitle & Live Sync Pill */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className={`text-lg font-bold tracking-tight ${headText}`}>{meta.title}</h2>
          <p className={`text-xs mt-0.5 ${mutedText}`}>{meta.subtitle}</p>
        </div>
        {(activeTab === 'command-center' || activeTab === 'users-360') && (
          <div className="flex items-center gap-2 shrink-0">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border tabular-nums ${
                darkTheme
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                  : 'bg-emerald-50 border-emerald-200 text-emerald-700'
              }`}
              title="Auto-syncs every 3 seconds while tab is visible"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              <span>Live • {syncLabel}</span>
            </span>
            <button
              type="button"
              disabled={refreshing}
              onClick={() => {
                playSound('click');
                void loadTab(false);
              }}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-semibold cursor-pointer active:scale-[0.98] disabled:opacity-50 ${subBg}`}
              title="Refresh now"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
          </div>
        )}
      </div>

      {error && <ErrorState title="User 360° Telemetry Error" message={error} onRetry={() => loadTab(false)} />}
      {loading && (activeTab === 'command-center' || activeTab === 'users-360') && <LoadingSkeleton rows={6} />}

      {!loading && !error && (
        <AnimatePresence mode="wait">
          <motion.div
            key={activeTab}
            initial={shouldReduceMotion ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={shouldReduceMotion ? undefined : { opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            className="space-y-5"
          >
            {/* TAB 1: COMMAND CENTER */}
            {activeTab === 'command-center' && overview && (
              <div className="space-y-5">
                <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4 items-stretch">
                  {[
                    { label: 'Total Users', val: overview.total_users, sub: `${overview.online_users} online now`, icon: <Users className="w-4 h-4 text-[#2855B8] shrink-0" /> },
                    { label: 'Online Now', val: overview.online_users, sub: `${overview.active_sessions} active sessions`, icon: <Activity className="w-4 h-4 text-emerald-500 shrink-0" /> },
                    { label: 'Active Sessions', val: overview.active_sessions, sub: 'Open auth sessions', icon: <KeyRound className="w-4 h-4 text-cyan-500 shrink-0" /> },
                    { label: 'Datasets Uploaded', val: overview.total_datasets, sub: 'Output snapshots', icon: <FileSpreadsheet className="w-4 h-4 text-indigo-500 shrink-0" /> },
                    {
                      label: 'Silver / Raw Rows',
                      val: overview.total_silver_rows,
                      sub: `${overview.total_raw_rows.toLocaleString()} raw / ${overview.total_quarantined_rows.toLocaleString()} quar.`,
                      icon: <Database className="w-4 h-4 text-violet-500 shrink-0" />,
                    },
                    { label: 'Total Tab Opens', val: overview.total_tab_opens, sub: 'Tracked interactions', icon: <BarChart3 className="w-4 h-4 text-amber-500 shrink-0" /> },
                  ].map((kpi, idx) => (
                    <AnimatedCard key={idx} className={`p-4 border min-w-0 overflow-hidden flex flex-col justify-between h-full ${cardBg}`}>
                      <div className="flex items-center justify-between gap-2 min-w-0">
                        <span className={`text-[11px] font-semibold uppercase tracking-wider truncate ${mutedText}`}>{kpi.label}</span>
                        {kpi.icon}
                      </div>
                      <div className={`text-xl lg:text-2xl font-bold mt-2 tabular-nums truncate ${headText}`}>
                        <AnimatedCounter value={kpi.val} />
                      </div>
                      <div className={`text-[11px] mt-1 truncate ${mutedText}`} title={kpi.sub}>{kpi.sub}</div>
                    </AnimatedCard>
                  ))}
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                  <AnimatedChartContainer className={`lg:col-span-2 p-5 border rounded-2xl ${cardBg}`}>
                    <div className="flex items-center justify-between mb-4">
                      <div>
                        <h3 className={`text-sm font-bold ${headText}`}>Top Tabs Opened</h3>
                        <p className={`text-xs ${mutedText}`}>Aggregated telemetry across all authenticated users</p>
                      </div>
                    </div>
                    <div className="h-72">
                      {topTabsChartData.length === 0 ? (
                        <div className={`h-full flex items-center justify-center text-xs ${mutedText}`}>
                          No tab telemetry recorded yet.
                        </div>
                      ) : (
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={topTabsChartData} margin={{ top: 8, right: 16, left: 0, bottom: 20 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#e2e8f0'} />
                            <XAxis dataKey="name" tick={{ fontSize: 11, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                            <YAxis tick={{ fontSize: 11, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                            <Tooltip
                              contentStyle={{
                                backgroundColor: darkTheme ? '#0f172a' : '#ffffff',
                                borderColor: darkTheme ? '#334155' : '#e2e8f0',
                                borderRadius: 10,
                                fontSize: 12,
                              }}
                            />
                            <Bar dataKey="opens" name="Total Opens" fill="#2855B8" radius={[6, 6, 0, 0]} {...chartAnim} />
                          </BarChart>
                        </ResponsiveContainer>
                      )}
                    </div>
                  </AnimatedChartContainer>

                  <AnimatedCard className={`p-5 border rounded-2xl ${cardBg}`}>
                    <div className="flex items-center justify-between mb-3">
                      <h3 className={`text-sm font-bold ${headText}`}>Recent Events</h3>
                      <Clock className={`w-4 h-4 ${mutedText}`} />
                    </div>
                    <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
                      {(overview.recent_events || []).length === 0 ? (
                        <p className={`text-xs ${mutedText}`}>No recent sign-ins or dataset captures.</p>
                      ) : (
                        overview.recent_events.map((ev, i) => (
                          <div key={i} className={`p-2.5 rounded-xl border text-xs ${subBg}`}>
                            <div className="flex items-center justify-between gap-2">
                              <span className={`font-semibold px-1.5 py-0.5 rounded text-[10px] ${
                                ev.event_type === 'SIGN_IN'
                                  ? 'bg-emerald-500/15 text-emerald-500'
                                  : 'bg-indigo-500/15 text-indigo-400'
                              }`}>
                                {ev.event_type}
                              </span>
                              <span className={`text-[10px] font-mono ${mutedText}`}>{ev.occurred_at}</span>
                            </div>
                            <div className={`font-medium mt-1 truncate ${headText}`}>{ev.email || ev.user_id}</div>
                            <div className={`text-[11px] mt-0.5 ${mutedText}`}>{ev.summary}</div>
                          </div>
                        ))
                      )}
                    </div>
                  </AnimatedCard>
                </div>
              </div>
            )}

            {/* TAB 2: USERS 360° DIRECTORY */}
            {activeTab === 'users-360' && (
              <div className="space-y-4">
                <div className={`p-4 rounded-2xl border flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
                  <div className="flex flex-wrap items-center gap-2.5 flex-1">
                    <div className={`flex items-center gap-2 px-3 py-1.5 rounded-lg border min-w-[220px] flex-1 max-w-sm ${subBg}`}>
                      <Search className={`w-3.5 h-3.5 ${mutedText}`} />
                      <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder="Search name, email, user ID, tenant..."
                        className="bg-transparent text-xs outline-none w-full"
                      />
                    </div>
                    <select
                      value={regionFilter}
                      onChange={(e) => setRegionFilter(e.target.value)}
                      className={`px-3 py-1.5 rounded-lg border text-xs outline-none ${subBg}`}
                    >
                      <option value="">All Regions</option>
                      <option value="Global">Global</option>
                      <option value="Asia-Pacific">Asia-Pacific</option>
                      <option value="Europe">Europe</option>
                      <option value="North America">North America</option>
                      <option value="South America">South America</option>
                      <option value="Middle East & Africa">Middle East & Africa</option>
                    </select>
                    <label className="flex items-center gap-2 text-xs font-medium cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={onlineOnly}
                        onChange={(e) => setOnlineOnly(e.target.checked)}
                        className="rounded border-slate-400"
                      />
                      <span>Online Only</span>
                    </label>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`text-xs font-mono ${mutedText}`}>{usersTotal} unique users</span>
                    <button
                      type="button"
                      disabled={refreshing}
                      onClick={() => {
                        playSound('click');
                        void loadTab(false);
                      }}
                      className={`p-1.5 rounded-lg border cursor-pointer disabled:opacity-50 ${subBg}`}
                      title="Reload Users"
                    >
                      <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
                    </button>
                  </div>
                </div>

                <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className={`border-b ${darkTheme ? 'bg-slate-800/60 border-slate-800 text-slate-300' : 'bg-slate-50 border-slate-200 text-slate-600'}`}>
                        <tr>
                          <th className="py-3 px-4 font-semibold">User</th>
                          <th className="py-3 px-3 font-semibold">Role</th>
                          <th className="py-3 px-3 font-semibold">Tenant / Workspace</th>
                          <th className="py-3 px-3 font-semibold">Status</th>
                          <th className="py-3 px-3 font-semibold text-right">Sessions</th>
                          <th className="py-3 px-3 font-semibold text-right">Datasets</th>
                          <th className="py-3 px-3 font-semibold text-right">Tab Opens</th>
                          <th className="py-3 px-3 font-semibold">Last Sign-In</th>
                          <th className="py-3 px-3 font-semibold">Last Sign-Out</th>
                          <th className="py-3 px-4 font-semibold text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/20">
                        {users.length === 0 ? (
                          <tr>
                            <td colSpan={10} className={`py-8 text-center ${mutedText}`}>
                              No matching users found.
                            </td>
                          </tr>
                        ) : (
                          users.map((u) => (
                            <tr
                              key={u.user_id}
                              onClick={() => {
                                playSound('click');
                                setSelectedUserId(u.user_id);
                              }}
                              className={`cursor-pointer transition-colors ${
                                darkTheme ? 'hover:bg-slate-800/50' : 'hover:bg-slate-50'
                              }`}
                            >
                              <td className="py-3 px-4">
                                <div className={`font-semibold ${headText}`}>{u.full_name}</div>
                                <div className={`text-[11px] font-mono ${mutedText}`}>{u.email}</div>
                              </td>
                              <td className="py-3 px-3 font-mono text-[11px]">{u.role}</td>
                              <td className="py-3 px-3 font-mono text-[11px]">{u.tenant_id}</td>
                              <td className="py-3 px-3">
                                <span
                                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                    u.is_online
                                      ? 'bg-emerald-500/15 text-emerald-500 border border-emerald-500/30'
                                      : 'bg-slate-500/15 text-slate-400 border border-slate-500/30'
                                  }`}
                                >
                                  <span className={`w-1.5 h-1.5 rounded-full ${u.is_online ? 'bg-emerald-400' : 'bg-slate-400'}`} />
                                  {u.is_online ? 'Online' : 'Offline'}
                                </span>
                              </td>
                              <td className="py-3 px-3 text-right font-mono">{u.session_count}</td>
                              <td className="py-3 px-3 text-right font-mono">{u.dataset_count}</td>
                              <td className="py-3 px-3 text-right font-mono">{u.total_tab_opens}</td>
                              <td className={`py-3 px-3 font-mono text-[11px] ${mutedText}`}>{u.last_sign_in || '—'}</td>
                              <td className={`py-3 px-3 font-mono text-[11px] ${mutedText}`}>{u.last_sign_out || '—'}</td>
                              <td className="py-3 px-4 text-right">
                                <button
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    playSound('click');
                                    setSelectedUserId(u.user_id);
                                  }}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-[11px] font-semibold cursor-pointer"
                                >
                                  <Eye className="w-3 h-3" />
                                  <span>Open 360°</span>
                                </button>
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}

            {/* TABS 3–13 (Lazy-loaded on demand) */}
            <Suspense fallback={<LoadingSkeleton rows={5} />}>
              {activeTab === 'sessions-auth' && (
                <SessionsTab darkTheme={darkTheme} onSelectUser={(uid) => setSelectedUserId(uid)} />
              )}
              {activeTab === 'dataset-vault' && (
                <DatasetVaultTab darkTheme={darkTheme} onSelectUser={(uid) => setSelectedUserId(uid)} />
              )}
              {activeTab === 'bi-output-replay' && <BiOutputReplayTab darkTheme={darkTheme} />}
              {activeTab === 'activity-analytics' && (
                <ActivityAnalyticsTab darkTheme={darkTheme} onSelectUser={(uid) => setSelectedUserId(uid)} />
              )}
              {activeTab === 'data-quality-alerts' && (
                <DataQualityAlertsTab darkTheme={darkTheme} onSelectUser={(uid) => setSelectedUserId(uid)} />
              )}
              {activeTab === 'system-governance' && <SystemGovernanceTab darkTheme={darkTheme} />}
              {activeTab === 'api-metrics' && <ApiMetricsTab darkTheme={darkTheme} />}
              {activeTab === 'alerts-center' && (
                <AlertsCenterTab darkTheme={darkTheme} onSelectUser={(uid) => setSelectedUserId(uid)} />
              )}
              {activeTab === 'quotas-access' && (
                <QuotasTab darkTheme={darkTheme} onSelectUser={(uid) => setSelectedUserId(uid)} />
              )}
              {activeTab === 'announcements' && <AnnouncementsTab darkTheme={darkTheme} />}
              {activeTab === 'scheduled-digests' && <ScheduledDigestsTab darkTheme={darkTheme} />}
              {activeTab === 'data-lineage' && <DataLineageTab darkTheme={darkTheme} />}
            </Suspense>
          </motion.div>
        </AnimatePresence>
      )}

      {/* Slide-over Container wired with User360Drawer */}
      <AnimatePresence>
        {selectedUserId && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex justify-end"
            onClick={() => setSelectedUserId(null)}
          >
            <motion.aside
              initial={{ x: '100%' }}
              animate={{ x: 0 }}
              exit={{ x: '100%' }}
              transition={{ type: 'spring', damping: 28, stiffness: 280 }}
              onClick={(e) => e.stopPropagation()}
              className={`w-full max-w-3xl h-full border-l p-6 overflow-hidden shadow-2xl ${cardBg}`}
            >
              <Suspense fallback={<LoadingSkeleton rows={6} />}>
                <User360Drawer
                  userId={selectedUserId}
                  onClose={() => setSelectedUserId(null)}
                  darkTheme={darkTheme}
                />
              </Suspense>
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
