import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Database,
  FileSpreadsheet,
  KeyRound,
  User as UserIcon,
  X,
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
  AdminUser360DetailResponse,
  adminUser360Api,
} from '../../api/adminUser360';
import { useSound } from '../../context/SoundContext';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { DatasetOutputViewer } from './DatasetOutputViewer';
import { useChartAnimationProps } from '../../utils/chartAnimation';

type DrawerSubTab = 'profile' | 'sessions' | 'datasets' | 'outputs' | 'activity';

interface User360DrawerProps {
  userId: string;
  onClose: () => void;
  darkTheme?: boolean;
}

const SUBTABS: { id: DrawerSubTab; label: string; icon: React.ReactNode }[] = [
  { id: 'profile', label: 'Profile & Summary', icon: <UserIcon className="w-3.5 h-3.5" /> },
  { id: 'sessions', label: 'Sign-In / Out', icon: <KeyRound className="w-3.5 h-3.5" /> },
  { id: 'datasets', label: 'Datasets & Exact Data', icon: <Database className="w-3.5 h-3.5" /> },
  { id: 'outputs', label: 'BI Outputs & Graphs', icon: <BarChart3 className="w-3.5 h-3.5" /> },
  { id: 'activity', label: 'Tab Activity', icon: <Activity className="w-3.5 h-3.5" /> },
];

export const User360Drawer: React.FC<User360DrawerProps> = ({
  userId,
  onClose,
  darkTheme = false,
}) => {
  const { playSound } = useSound();
  const chartAnim = useChartAnimationProps();
  const [subTab, setSubTab] = useState<DrawerSubTab>('profile');
  const [detail, setDetail] = useState<AdminUser360DetailResponse | null>(null);
  const [selectedDatasetVersionId, setSelectedDatasetVersionId] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminUser360Api.getUserDetail(userId);
      setDetail(res);
      if (res.datasets.length > 0) {
        setSelectedDatasetVersionId((prev) => prev || res.datasets[0].dataset_version_id);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load User 360° profile.');
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const tabChartData = (detail?.tab_activity || []).slice(0, 12).map((t) => ({
    name: t.subtab_key ? `${t.tab_key}:${t.subtab_key}` : t.tab_key,
    opens: t.total_opens,
    dwell_sec: Math.round(t.total_dwell_ms / 1000),
  }));

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-start justify-between border-b pb-4 mb-4 border-slate-700/20">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className={`text-base font-bold ${headText}`}>
              {detail?.profile.full_name || 'User 360° Workspace'}
            </h3>
            {detail?.profile && (
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                  detail.profile.is_online
                    ? 'bg-emerald-500/15 text-emerald-500 border border-emerald-500/30'
                    : 'bg-slate-500/15 text-slate-400 border border-slate-500/30'
                }`}
              >
                {detail.profile.is_online ? 'Online' : 'Offline'}
              </span>
            )}
          </div>
          <p className={`text-xs font-mono mt-0.5 ${mutedText}`}>
            {detail?.profile.email || userId} • {detail?.profile.tenant_id || ''}
          </p>
        </div>
        <button
          onClick={onClose}
          className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`}
          aria-label="Close User 360 Drawer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* 5 Structured Sub-Tabs */}
      <div className={`p-1 rounded-xl border flex items-center gap-1 overflow-x-auto mb-4 ${subBg}`}>
        {SUBTABS.map((t) => (
          <button
            key={t.id}
            onClick={() => {
              playSound('droplet');
              setSubTab(t.id);
            }}
            className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold whitespace-nowrap cursor-pointer transition-all ${
              subTab === t.id
                ? 'bg-[#2855B8] text-white shadow-xs'
                : mutedText
            }`}
          >
            {t.icon}
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      {loading && <LoadingSkeleton rows={6} />}
      {error && <ErrorState title="User 360° Error" message={error} onRetry={loadDetail} />}

      {!loading && !error && detail && (
        <div className="flex-1 overflow-y-auto pr-1 space-y-4">
          {/* 1. Profile & Summary */}
          {subTab === 'profile' && (
            <div className="space-y-4">
              <div className="grid grid-cols-3 gap-3 items-stretch">
                {[
                  { label: 'Sessions', val: detail.profile.session_count },
                  { label: 'Datasets', val: detail.profile.dataset_count },
                  { label: 'Tab Opens', val: detail.profile.total_tab_opens },
                ].map((k, idx) => (
                  <div key={idx} className={`p-3.5 rounded-xl border min-w-0 overflow-hidden ${subBg}`}>
                    <div className={`text-[10px] font-semibold uppercase truncate ${mutedText}`}>{k.label}</div>
                    <div className={`text-xl font-bold font-mono tabular-nums mt-1 ${headText}`}>{k.val}</div>
                  </div>
                ))}
              </div>
              <div className={`p-4 rounded-xl border space-y-2 text-xs ${cardBg}`}>
                <div className="grid grid-cols-2 gap-2">
                  <div><span className={mutedText}>User ID:</span> <span className="font-mono">{detail.profile.user_id}</span></div>
                  <div><span className={mutedText}>Role:</span> <span className="font-mono">{detail.profile.role}</span></div>
                  <div><span className={mutedText}>Tenant / Workspace:</span> <span className="font-mono">{detail.profile.tenant_id}</span></div>
                  <div><span className={mutedText}>Account Active:</span> <span className="font-mono">{detail.profile.is_active ? 'Yes' : 'No'}</span></div>
                  <div><span className={mutedText}>Last Sign-In:</span> <span className="font-mono">{detail.profile.last_sign_in || '—'}</span></div>
                  <div><span className={mutedText}>Last Sign-Out:</span> <span className="font-mono">{detail.profile.last_sign_out || '—'}</span></div>
                </div>
              </div>
            </div>
          )}

          {/* 2. Sign-In / Out */}
          {subTab === 'sessions' && (
            <div className={`rounded-xl border overflow-hidden ${cardBg}`}>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                    <tr>
                      <th className="py-2.5 px-3 font-semibold">Signed In</th>
                      <th className="py-2.5 px-3 font-semibold">Signed Out</th>
                      <th className="py-2.5 px-3 font-semibold">Duration</th>
                      <th className="py-2.5 px-3 font-semibold">Reason</th>
                      <th className="py-2.5 px-3 font-semibold">IP Prefix</th>
                      <th className="py-2.5 px-3 font-semibold">User Agent</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/20">
                    {detail.recent_sessions.length === 0 ? (
                      <tr><td colSpan={6} className={`py-6 text-center ${mutedText}`}>No sessions recorded.</td></tr>
                    ) : (
                      detail.recent_sessions.map((s) => (
                        <tr key={s.session_id}>
                          <td className="py-2 px-3 font-mono text-[11px] whitespace-nowrap">{s.signed_in_at}</td>
                          <td className={`py-2 px-3 font-mono text-[11px] whitespace-nowrap ${mutedText}`}>{s.signed_out_at || 'Active'}</td>
                          <td className="py-2 px-3 font-mono text-[11px]">
                            {s.duration_seconds !== null ? `${s.duration_seconds}s` : '—'}
                          </td>
                          <td className="py-2 px-3">
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-slate-500/15">{s.logout_reason}</span>
                          </td>
                          <td className={`py-2 px-3 font-mono text-[11px] ${mutedText}`}>{s.ip_prefix || '—'}</td>
                          <td className={`py-2 px-3 text-[11px] max-w-[180px] truncate ${mutedText}`} title={s.user_agent || ''}>
                            {s.user_agent || '—'}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 3. Datasets & Exact Data */}
          {subTab === 'datasets' && (
            <div className={`rounded-xl border overflow-hidden ${cardBg}`}>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                    <tr>
                      <th className="py-2.5 px-3 font-semibold">Filename</th>
                      <th className="py-2.5 px-3 font-semibold">Format</th>
                      <th className="py-2.5 px-3 font-semibold text-right">Raw / Silver / Quar.</th>
                      <th className="py-2.5 px-3 font-semibold">Date Range</th>
                      <th className="py-2.5 px-3 font-semibold text-right">Revenue (GBP)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/20">
                    {detail.datasets.length === 0 ? (
                      <tr><td colSpan={5} className={`py-6 text-center ${mutedText}`}>No dataset snapshots captured.</td></tr>
                    ) : (
                      detail.datasets.map((d) => (
                        <tr
                          key={d.snapshot_id}
                          onClick={() => {
                            playSound('click');
                            setSelectedDatasetVersionId(d.dataset_version_id);
                            setSubTab('outputs');
                          }}
                          className={`cursor-pointer ${darkTheme ? 'hover:bg-slate-800/50' : 'hover:bg-slate-50'}`}
                        >
                          <td className="py-2.5 px-3">
                            <div className="flex items-center gap-1.5 font-semibold text-[#2855B8]">
                              <FileSpreadsheet className="w-3.5 h-3.5" />
                              <span>{d.filename}</span>
                            </div>
                            <div className={`text-[10px] font-mono ${mutedText}`}>{d.dataset_version_id}</div>
                          </td>
                          <td className="py-2.5 px-3 font-mono text-[11px]">{d.file_format}</td>
                          <td className="py-2.5 px-3 text-right font-mono text-[11px]">
                            {d.raw_row_count.toLocaleString()} / {d.silver_row_count.toLocaleString()} / {d.quarantine_row_count.toLocaleString()}
                          </td>
                          <td className={`py-2.5 px-3 font-mono text-[11px] ${mutedText}`}>
                            {d.date_range_start || '—'} → {d.date_range_end || '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono font-semibold">
                            £{d.total_revenue_gbp.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 4. BI Outputs & Graphs */}
          {subTab === 'outputs' && (
            <div className="space-y-4">
              {detail.datasets.length === 0 ? (
                <div className={`p-6 rounded-xl border text-center text-xs ${subBg}`}>
                  This user has no captured dataset outputs yet.
                </div>
              ) : (
                <>
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <label className={`text-xs font-semibold ${mutedText}`}>Dataset Version:</label>
                    <select
                      value={selectedDatasetVersionId}
                      onChange={(e) => setSelectedDatasetVersionId(e.target.value)}
                      className={`px-3 py-1.5 rounded-lg border text-xs flex-1 max-w-md outline-none ${subBg}`}
                    >
                      {detail.datasets.map((d) => (
                        <option key={d.dataset_version_id} value={d.dataset_version_id}>
                          {d.filename} ({d.dataset_version_id})
                        </option>
                      ))}
                    </select>
                  </div>
                  {selectedDatasetVersionId && (
                    <DatasetOutputViewer
                      userId={userId}
                      datasetVersionId={selectedDatasetVersionId}
                      darkTheme={darkTheme}
                    />
                  )}
                </>
              )}
            </div>
          )}

          {/* 5. Tab Activity */}
          {subTab === 'activity' && (
            <div className="space-y-4">
              <div className={`p-4 rounded-xl border ${cardBg}`}>
                <h4 className={`text-xs font-bold mb-3 ${headText}`}>Tab & Sub-Tab Open Counts</h4>
                <div className="h-56">
                  {tabChartData.length === 0 ? (
                    <div className={`h-full flex items-center justify-center text-xs ${mutedText}`}>No tab activity recorded.</div>
                  ) : (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart layout="vertical" data={tabChartData} margin={{ top: 4, right: 16, left: 20, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#e2e8f0'} />
                        <XAxis type="number" tick={{ fontSize: 10, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                        <YAxis dataKey="name" type="category" width={120} tick={{ fontSize: 10, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: darkTheme ? '#0f172a' : '#ffffff',
                            borderColor: darkTheme ? '#334155' : '#e2e8f0',
                            borderRadius: 8,
                            fontSize: 11,
                          }}
                        />
                        <Bar dataKey="opens" name="Opens" fill="#2855B8" radius={[0, 4, 4, 0]} {...chartAnim} />
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>

              <div className={`rounded-xl border overflow-hidden ${cardBg}`}>
                <table className="w-full text-left text-xs">
                  <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                    <tr>
                      <th className="py-2 px-3 font-semibold">Tab</th>
                      <th className="py-2 px-3 font-semibold">Sub-Tab</th>
                      <th className="py-2 px-3 font-semibold text-right">Opens</th>
                      <th className="py-2 px-3 font-semibold text-right">Dwell Time</th>
                      <th className="py-2 px-3 font-semibold">Last Opened</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/20">
                    {detail.tab_activity.length === 0 ? (
                      <tr><td colSpan={5} className={`py-6 text-center ${mutedText}`}>No tab activity recorded.</td></tr>
                    ) : (
                      detail.tab_activity.map((t, idx) => (
                        <tr key={idx}>
                          <td className="py-2 px-3 font-mono font-semibold">{t.tab_key}</td>
                          <td className={`py-2 px-3 font-mono ${mutedText}`}>{t.subtab_key || '—'}</td>
                          <td className="py-2 px-3 text-right font-mono">{t.total_opens}</td>
                          <td className={`py-2 px-3 text-right font-mono ${mutedText}`}>
                            {Math.round(t.total_dwell_ms / 1000)}s
                          </td>
                          <td className={`py-2 px-3 font-mono text-[11px] ${mutedText}`}>{t.last_opened_at || '—'}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
