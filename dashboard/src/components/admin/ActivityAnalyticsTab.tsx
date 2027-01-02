import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AdminTabActivityResponse, adminOpsApi, adminUser360Api, UserActionEventItem } from '../../api/adminUser360';
import { AnimatedChartContainer } from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { useChartAnimationProps } from '../../utils/chartAnimation';

interface ActivityAnalyticsTabProps {
  darkTheme: boolean;
  onSelectUser: (userId: string) => void;
}

export const ActivityAnalyticsTab: React.FC<ActivityAnalyticsTabProps> = ({ darkTheme, onSelectUser }) => {
  const chartAnim = useChartAnimationProps();
  const [data, setData] = useState<AdminTabActivityResponse | null>(null);
  const [recentActions, setRecentActions] = useState<UserActionEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [actRes, uaRes] = await Promise.all([
        adminUser360Api.getActivity(),
        adminOpsApi.listUserActions({ limit: 25 }).catch(() => ({ items: [], total_count: 0 })),
      ]);
      setData(actRes);
      setRecentActions(uaRes.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load activity analytics.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState title="Activity Analytics Error" message={error} onRetry={load} />;

  const chartData = (data?.tab_totals || []).slice(0, 15).map((t) => ({
    name: t.subtab_key ? `${t.tab_key}:${t.subtab_key}` : t.tab_key,
    opens: t.total_opens,
    dwell_sec: Math.round(t.total_dwell_ms / 1000),
  }));

  return (
    <div className="space-y-5">
      <AnimatedChartContainer className={`p-5 border rounded-2xl ${cardBg}`}>
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className={`text-sm font-bold ${headText}`}>Tab &amp; Sub-Tab Engagement</h3>
            <p className={`text-xs ${mutedText}`}>Total opens across all authenticated users</p>
          </div>
          <button onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="h-72">
          {chartData.length === 0 ? (
            <div className={`h-full flex items-center justify-center text-xs ${mutedText}`}>No tab telemetry recorded yet.</div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#e2e8f0'} />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                <YAxis tick={{ fontSize: 11, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: darkTheme ? '#0f172a' : '#ffffff',
                    borderColor: darkTheme ? '#334155' : '#e2e8f0',
                    borderRadius: 10,
                    fontSize: 12,
                  }}
                />
                <Bar dataKey="opens" name="Total Opens" fill="#25B8BA" radius={[6, 6, 0, 0]} {...chartAnim} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </AnimatedChartContainer>

      <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
        <div className="px-4 py-3 border-b border-slate-700/20">
          <h3 className={`text-sm font-bold ${headText}`}>Top Engaged Users Leaderboard</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
              <tr>
                <th className="py-2.5 px-4 font-semibold">User</th>
                <th className="py-2.5 px-3 font-semibold">Tenant</th>
                <th className="py-2.5 px-3 font-semibold text-right">Total Opens</th>
                <th className="py-2.5 px-3 font-semibold text-right">Distinct Tabs</th>
                <th className="py-2.5 px-4 font-semibold text-right">Total Dwell</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/20">
              {(data?.top_engaged_users || []).length === 0 ? (
                <tr><td colSpan={5} className={`py-6 text-center ${mutedText}`}>No user activity recorded.</td></tr>
              ) : (
                data!.top_engaged_users.map((u) => (
                  <tr
                    key={u.user_id}
                    onClick={() => onSelectUser(u.user_id)}
                    className={`cursor-pointer ${darkTheme ? 'hover:bg-slate-800/50' : 'hover:bg-slate-50'}`}
                  >
                    <td className="py-2.5 px-4">
                      <div className={`font-semibold ${headText}`}>{u.full_name}</div>
                      <div className="text-[11px] font-mono text-[#2855B8]">{u.email}</div>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px]">{u.tenant_id}</td>
                    <td className="py-2.5 px-3 text-right font-mono font-semibold">{u.total_opens}</td>
                    <td className="py-2.5 px-3 text-right font-mono">{u.distinct_tabs}</td>
                    <td className={`py-2.5 px-4 text-right font-mono ${mutedText}`}>
                      {Math.round(u.total_dwell_ms / 1000)}s
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Recent Granular User Actions (Exports, AI, ML, Dataset Actions) */}
      <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
        <div className="px-4 py-3 border-b border-slate-700/20">
          <h3 className={`text-sm font-bold ${headText}`}>Recent User Actions</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
              <tr>
                <th className="py-2.5 px-4 font-semibold">Action</th>
                <th className="py-2.5 px-3 font-semibold">User</th>
                <th className="py-2.5 px-3 font-semibold">Target</th>
                <th className="py-2.5 px-4 font-semibold">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/20">
              {recentActions.length === 0 ? (
                <tr><td colSpan={4} className={`py-6 text-center ${mutedText}`}>No granular user actions recorded yet.</td></tr>
              ) : (
                recentActions.map((act) => (
                  <tr
                    key={act.event_id}
                    onClick={() => onSelectUser(act.user_id)}
                    className={`cursor-pointer ${darkTheme ? 'hover:bg-slate-800/50' : 'hover:bg-slate-50'}`}
                  >
                    <td className="py-2 px-4 font-mono font-semibold text-[#2855B8]">{act.action_type}</td>
                    <td className="py-2 px-3 font-mono text-[11px]">{act.email || act.user_id}</td>
                    <td className={`py-2 px-3 font-mono text-[11px] ${mutedText}`}>{act.target_ref || '—'}</td>
                    <td className={`py-2 px-4 font-mono text-[11px] ${mutedText}`}>{act.created_at}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
