import React, { useEffect, useMemo, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import {
  ShieldCheck,
  Activity,
  Database,
  ArrowRight,
  Search,
  Download,
  Lock,
  Layers,
  Clock,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import {
  ActivityLogItem,
  LoginHistoryItem,
  DatasetHistoryItem,
  ManifestItem,
  ActiveVersionResponse,
} from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { ErrorState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';

interface AuditLineageViewProps {
  refreshTrigger: number;
}

export const AuditLineageView: React.FC<AuditLineageViewProps> = ({ refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading, tenantId } = useAuth();
  const shouldReduceMotion = useReducedMotion();

  const [activities, setActivities] = useState<ActivityLogItem[]>([]);
  const [logins, setLogins] = useState<LoginHistoryItem[]>([]);
  const [uploads, setUploads] = useState<DatasetHistoryItem[]>([]);
  const [manifests, setManifests] = useState<ManifestItem[]>([]);
  const [activeVersion, setActiveVersion] = useState<ActiveVersionResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [searchTerm, setSearchTerm] = useState<string>('');
  const [actionFilter, setActionFilter] = useState<string>('');

  const fetchAuditAndLineage = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const [actResp, loginResp, histResp, manResp, avResp] = await Promise.all([
        apiService.getActivityLogs(100).catch(() => ({ items: [], total_count: 0 })),
        apiService.getLoginHistory(50).catch(() => ({ items: [], total_count: 0 })),
        apiService.getDatasetHistory().catch(() => ({ items: [], total_count: 0 })),
        apiService.getManifests().catch(() => ({ items: [], total_count: 0 })),
        apiService.getActiveDataset().catch(() => null),
      ]);
      setActivities(actResp.items);
      setLogins(loginResp.items);
      setUploads(histResp.items);
      setManifests(manResp.items);
      setActiveVersion(avResp);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load audit trail & lineage.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchAuditAndLineage();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger]);

  const activeManifest = useMemo(() => {
    if (!manifests.length) return null;
    if (activeVersion) {
      return (
        manifests.find(
          (m) =>
            m.upload_id === activeVersion.active_upload_id &&
            m.fencing_token === activeVersion.active_fencing_token
        ) || manifests[0]
      );
    }
    return manifests[0];
  }, [manifests, activeVersion]);

  const actionTypes = useMemo(
    () => Array.from(new Set(activities.map((a) => a.action_type))).sort(),
    [activities]
  );

  const actionDistribution = useMemo(() => {
    const counts = new Map<string, number>();
    for (const a of activities) {
      counts.set(a.action_type, (counts.get(a.action_type) || 0) + 1);
    }
    return Array.from(counts.entries())
      .map(([action, count]) => ({ action, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 8);
  }, [activities]);

  const filteredActivities = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return activities.filter((a) => {
      if (actionFilter && a.action_type !== actionFilter) return false;
      if (!q) return true;
      return (
        a.action_type.toLowerCase().includes(q) ||
        a.user_id.toLowerCase().includes(q) ||
        (a.resource_type && a.resource_type.toLowerCase().includes(q)) ||
        (a.resource_id && a.resource_id.toLowerCase().includes(q))
      );
    });
  }, [activities, actionFilter, searchTerm]);

  const exportAuditCsv = () => {
    const header = 'Timestamp,Tenant,User ID,Role,Action Type,Resource Type,Resource ID,IP Address\n';
    const rows = filteredActivities
      .map((a) =>
        [
          a.created_at,
          a.tenant_id,
          a.user_id,
          a.user_role,
          a.action_type,
          a.resource_type || '',
          a.resource_id || '',
          a.ip_address || '',
        ]
          .map((v) => `"${String(v).replace(/"/g, '""')}"`)
          .join(',')
      )
      .join('\n');
    const blob = new Blob([header + rows], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `audit_trail_${tenantId.toLowerCase()}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  if (authLoading || (isAuthenticated && loading)) {
    return <LoadingSkeleton rows={6} className="p-6" />;
  }

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Audit Trail & Lineage Authentication Required"
        description="Please log in to inspect tenant-scoped audit logs, Medallion data lineage, and security events."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState title="Audit Trail Error" message={error} onRetry={fetchAuditAndLineage} />
      </div>
    );
  }

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-emerald-600" />
            Audit Trail &amp; Medallion Data Lineage
            <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
              {tenantId}
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Live Bronze → Staging → Silver → Gold transformation provenance, user audit logs, and security events
          </p>
        </div>

        <button
          type="button"
          onClick={exportAuditCsv}
          className="flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-[#152747] hover:bg-[#1E3764] text-white text-xs font-semibold shadow-sm transition-all"
        >
          <Download className="w-3.5 h-3.5" />
          <span>Export Audit CSV</span>
        </button>
      </div>

      {/* Audit & Lineage KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <AnimatedCard className="p-5 bg-white">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Audit Activity Events</p>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            <AnimatedCounter value={activities.length} decimals={0} className="text-slate-900" />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
            <span className="text-slate-500">Distinct Actions</span>
            <span className="font-mono font-semibold text-[#2855B8]">{actionTypes.length}</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Security &amp; Login Events</p>
          <div className="mt-2 text-2xl font-bold text-[#7657D6]">
            <AnimatedCounter value={logins.length} decimals={0} className="text-[#7657D6]" />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
            <span className="text-slate-500">Failed Attempts</span>
            <span className="font-mono font-semibold text-rose-600">
              {logins.filter((l) => l.login_status !== 'SUCCESS').length}
            </span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Dataset Uploads</p>
          <div className="mt-2 text-2xl font-bold text-[#2855B8]">
            <AnimatedCounter value={uploads.length} decimals={0} className="text-[#2855B8]" />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
            <span className="text-slate-500">Manifests</span>
            <span className="font-mono font-semibold text-slate-700">{manifests.length}</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Active Pipeline Token</p>
          <div className="mt-2 text-2xl font-bold text-emerald-700 font-mono">
            {activeVersion ? `#${activeVersion.active_fencing_token}` : 'None'}
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
            <span className="text-slate-500">Upload ID</span>
            <span className="font-mono font-semibold text-slate-700 truncate max-w-[140px]">
              {activeVersion?.active_upload_id || 'N/A'}
            </span>
          </div>
        </AnimatedCard>
      </div>

      {/* Medallion Lineage Flow: Bronze -> Staging -> Silver -> Gold */}
      <AnimatedCard hoverEffect={false} className="p-5 bg-white">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Layers className="w-4 h-4 text-[#2855B8]" />
              Bronze → Staging → Silver → Gold Lineage
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Active dataset transformation provenance and 3-stage reconciliation gates
            </p>
          </div>
          {activeVersion && (
            <span className="text-[11px] font-mono text-slate-500">
              Activated: {activeVersion.activated_at.replace('T', ' ').slice(0, 19)}
            </span>
          )}
        </div>

        {activeManifest ? (
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-stretch text-xs">
            <div className="p-4 rounded-xl bg-amber-50/70 border border-amber-200 flex flex-col justify-between">
              <div className="flex items-center justify-between">
                <span className="font-bold text-amber-900">1. Bronze / Raw</span>
                <ArrowRight className="w-3.5 h-3.5 text-amber-700 hidden md:block" />
              </div>
              <div className="text-xl font-mono font-extrabold text-amber-900 my-2">
                {activeManifest.staged_record_count.toLocaleString()}
              </div>
              <div className="text-[11px] text-amber-800 font-mono">
                Status: {activeManifest.status}
              </div>
            </div>

            <div className="p-4 rounded-xl bg-blue-50/70 border border-blue-200 flex flex-col justify-between">
              <div className="flex items-center justify-between">
                <span className="font-bold text-blue-900">2. Staging Gate</span>
                <ArrowRight className="w-3.5 h-3.5 text-blue-700 hidden md:block" />
              </div>
              <div className="text-xl font-mono font-extrabold text-blue-900 my-2">
                {activeManifest.staged_record_count.toLocaleString()}
              </div>
              <div className="text-[11px] text-blue-800 font-mono">
                Prepared: {activeManifest.prepared_at ? activeManifest.prepared_at.replace('T', ' ').slice(0, 19) : 'N/A'}
              </div>
            </div>

            <div className="p-4 rounded-xl bg-violet-50/70 border border-violet-200 flex flex-col justify-between">
              <div className="flex items-center justify-between">
                <span className="font-bold text-violet-900">3. Silver Validated</span>
                <ArrowRight className="w-3.5 h-3.5 text-violet-700 hidden md:block" />
              </div>
              <div className="text-xl font-mono font-extrabold text-violet-900 my-2">
                {activeManifest.valid_work_record_count.toLocaleString()}
              </div>
              <div className="text-[11px] text-violet-800 font-mono">
                Quarantined: {activeManifest.quarantine_record_count.toLocaleString()}
              </div>
            </div>

            <div className="p-4 rounded-xl bg-emerald-50/70 border border-emerald-200 flex flex-col justify-between">
              <div className="flex items-center justify-between">
                <span className="font-bold text-emerald-900">4. Gold Summaries</span>
                <Database className="w-3.5 h-3.5 text-emerald-700" />
              </div>
              <div className="text-xl font-mono font-extrabold text-emerald-900 my-2">
                {activeVersion ? 'ACTIVE' : 'PENDING'}
              </div>
              <div className="text-[11px] text-emerald-800 font-mono">
                Token: #{activeManifest.fencing_token}
              </div>
            </div>
          </div>
        ) : (
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-500">
            No dataset pipeline manifests recorded for {tenantId} yet.
          </div>
        )}
      </AnimatedCard>

      {/* Activity Distribution Chart + Security Login Events */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <AnimatedCard hoverEffect={false} className="lg:col-span-6 p-5 bg-white">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-1">
            <Activity className="w-4 h-4 text-[#2855B8]" />
            Audit Event Distribution
          </h3>
          <p className="text-xs text-slate-500 mb-4">
            Frequency of persisted tenant actions across authentication, datasets, and analytics
          </p>
          {actionDistribution.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-400">
              No audit activity recorded yet.
            </div>
          ) : (
            <div className="h-56 w-full">
              <AnimatedChartContainer>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={actionDistribution} margin={{ top: 10, right: 15, left: 0, bottom: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                    <XAxis dataKey="action" stroke="#64748B" fontSize={10} tickLine={false} interval={0} angle={-15} textAnchor="end" />
                    <YAxis stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#fff', border: '1px solid #E2E8F0', borderRadius: '10px' }} />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]} isAnimationActive={!shouldReduceMotion}>
                      {actionDistribution.map((_e, idx) => (
                        <Cell key={idx} fill={idx % 2 === 0 ? '#2855B8' : '#25B8BA'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </AnimatedChartContainer>
            </div>
          )}
        </AnimatedCard>

        <AnimatedCard hoverEffect={false} className="lg:col-span-6 p-0 overflow-hidden bg-white">
          <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
            <span className="text-xs font-bold text-slate-900 flex items-center gap-2">
              <Lock className="w-4 h-4 text-[#7657D6]" />
              Recent Security &amp; Login Events
            </span>
            <span className="text-xs font-mono text-slate-400">{logins.length} events</span>
          </div>
          <div className="overflow-x-auto max-h-64">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                <tr>
                  <th className="py-2.5 px-3">Timestamp</th>
                  <th className="py-2.5 px-3">Email</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {logins.slice(0, 25).map((l) => (
                  <tr key={l.login_id} className="hover:bg-slate-50">
                    <td className="py-2 px-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                      {l.logged_at.replace('T', ' ').slice(0, 19)}
                    </td>
                    <td className="py-2 px-3 text-slate-800 truncate max-w-[160px]">{l.email}</td>
                    <td className="py-2 px-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                          l.login_status === 'SUCCESS' ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
                        }`}
                      >
                        {l.login_status === 'SUCCESS' ? 'SUCCESS' : l.failure_reason || l.login_status}
                      </span>
                    </td>
                    <td className="py-2 px-3 font-mono text-[11px] text-slate-500">{l.ip_address || '—'}</td>
                  </tr>
                ))}
                {logins.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-slate-400">
                      No login events recorded.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </AnimatedCard>
      </div>

      {/* Dataset Upload & Transformation History */}
      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
          <span className="text-xs font-bold text-slate-900 flex items-center gap-2">
            <Clock className="w-4 h-4 text-[#25B8BA]" />
            Dataset Upload &amp; Transformation History
          </span>
          <span className="text-xs font-mono text-slate-400">{uploads.length} upload records</span>
        </div>
        <div className="overflow-x-auto max-h-72">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
              <tr>
                <th className="py-2.5 px-4">Upload ID</th>
                <th className="py-2.5 px-4">Source File</th>
                <th className="py-2.5 px-4">Type</th>
                <th className="py-2.5 px-4">Status</th>
                <th className="py-2.5 px-4 text-right">Token</th>
                <th className="py-2.5 px-4">Uploaded At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {uploads.map((u) => (
                <tr key={u.upload_id} className="hover:bg-slate-50">
                  <td className="py-2 px-4 font-mono font-bold text-[#2855B8]">{u.upload_id}</td>
                  <td className="py-2 px-4 text-slate-800">{u.source_file_name || '—'}</td>
                  <td className="py-2 px-4 font-mono text-[11px]">{u.upload_source_type}</td>
                  <td className="py-2 px-4">
                    <span className="px-2 py-0.5 rounded bg-blue-50 text-[#2855B8] font-mono text-[10px] font-semibold">
                      {u.status || 'RECORDED'}
                    </span>
                  </td>
                  <td className="py-2 px-4 text-right font-mono text-slate-600">#{u.fencing_token}</td>
                  <td className="py-2 px-4 font-mono text-[11px] text-slate-500">
                    {u.created_at ? u.created_at.replace('T', ' ').slice(0, 19) : '—'}
                  </td>
                </tr>
              ))}
              {uploads.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-slate-400">
                    No dataset uploads recorded for this tenant.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </AnimatedCard>

      {/* Searchable Tenant Activity Audit Log */}
      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <span className="text-xs font-bold text-slate-900">Tenant Activity Audit Log</span>
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search user, action, resource..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs focus:outline-none focus:border-[#2855B8]"
              />
            </div>
            <select
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] text-xs bg-white text-slate-700"
            >
              <option value="">All Action Types</option>
              {actionTypes.map((at) => (
                <option key={at} value={at}>
                  {at}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
              <tr>
                <th className="py-2.5 px-4">Timestamp</th>
                <th className="py-2.5 px-4">Action</th>
                <th className="py-2.5 px-4">User / Role</th>
                <th className="py-2.5 px-4">Resource</th>
                <th className="py-2.5 px-4">IP Address</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {filteredActivities.map((a) => (
                <tr key={a.activity_id} className="hover:bg-slate-50">
                  <td className="py-2 px-4 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                    {a.created_at.replace('T', ' ').slice(0, 19)}
                  </td>
                  <td className="py-2 px-4">
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 font-mono text-[10px] font-semibold">
                      {a.action_type}
                    </span>
                  </td>
                  <td className="py-2 px-4 font-mono text-slate-700">
                    {a.user_id} <span className="text-slate-400">({a.user_role})</span>
                  </td>
                  <td className="py-2 px-4 font-mono text-[11px] text-slate-600">
                    {a.resource_type ? `${a.resource_type}: ${a.resource_id || '—'}` : '—'}
                  </td>
                  <td className="py-2 px-4 font-mono text-[11px] text-slate-500">{a.ip_address || '—'}</td>
                </tr>
              ))}
              {filteredActivities.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-400">
                    No matching audit log entries.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </AnimatedCard>
    </AnimatedPage>
  );
};
