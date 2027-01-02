import React, { useCallback, useEffect, useState } from 'react';
import { BellRing, CheckCircle2, PlusCircle, RefreshCw } from 'lucide-react';
import {
  AdminAlertItem,
  adminOpsApi,
  AlertCategory,
  AlertSeverity,
} from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { LiveSensorsPanel } from './LiveSensorsPanel';

interface AlertsCenterTabProps {
  darkTheme: boolean;
  onSelectUser: (userId: string) => void;
}

export const AlertsCenterTab: React.FC<AlertsCenterTabProps> = ({ darkTheme, onSelectUser }) => {
  const [alerts, setAlerts] = useState<AdminAlertItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [severityFilter, setSeverityFilter] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Create form
  const [title, setTitle] = useState('');
  const [message, setMessage] = useState('');
  const [severity, setSeverity] = useState<AlertSeverity>('WARNING');
  const [category, setCategory] = useState<AlertCategory>('PERFORMANCE');
  const [creating, setCreating] = useState(false);
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminOpsApi.listAlerts({
        status: statusFilter || undefined,
        severity: severityFilter || undefined,
        limit: 100,
      });
      setAlerts(res.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load alerts.');
    } finally {
      setLoading(false);
    }
  }, [severityFilter, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !message.trim()) return;
    setCreating(true);
    setActionMsg(null);
    setActionErr(null);
    try {
      await adminOpsApi.createAlert({ severity, category, title: title.trim(), message: message.trim() });
      setTitle('');
      setMessage('');
      setActionMsg('Operational alert created.');
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to create alert.');
    } finally {
      setCreating(false);
    }
  };

  const handleStatus = async (alertId: string, nextStatus: 'ACKNOWLEDGED' | 'RESOLVED') => {
    setUpdatingId(alertId);
    setActionMsg(null);
    setActionErr(null);
    try {
      await adminOpsApi.updateAlertStatus(alertId, nextStatus);
      setActionMsg(`Alert ${nextStatus.toLowerCase()}.`);
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to update alert status.');
    } finally {
      setUpdatingId(null);
    }
  };

  const sevBadge = (sev: string) => {
    if (sev === 'CRITICAL') return 'bg-rose-500/15 text-rose-500 border-rose-500/30';
    if (sev === 'WARNING') return 'bg-amber-500/15 text-amber-500 border-amber-500/30';
    return 'bg-sky-500/15 text-sky-400 border-sky-500/30';
  };

  return (
    <div className="space-y-4">
      <LiveSensorsPanel darkTheme={darkTheme} />

      <form onSubmit={handleCreate} className={`p-4 rounded-2xl border space-y-3 ${cardBg}`}>
        <div className="flex items-center gap-2">
          <BellRing className="w-4 h-4 text-[#2855B8]" />
          <h3 className={`text-sm font-bold ${headText}`}>Create Operational Alert</h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-2.5">
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value as AlertSeverity)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value as AlertCategory)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="PERFORMANCE">PERFORMANCE</option>
            <option value="SECURITY">SECURITY</option>
            <option value="DATA_QUALITY">DATA_QUALITY</option>
            <option value="INGESTION">INGESTION</option>
            <option value="AI_ML">AI_ML</option>
            <option value="QUOTA">QUOTA</option>
          </select>
          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Alert title..."
            className={`px-3 py-2 rounded-lg border text-xs outline-none md:col-span-2 ${subBg}`}
          />
        </div>
        <div className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="text"
            required
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Alert details..."
            className={`px-3 py-2 rounded-lg border text-xs outline-none flex-1 ${subBg}`}
          />
          <button
            type="submit"
            disabled={creating}
            className="px-4 py-2 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            <span>{creating ? 'Creating...' : 'Create Alert'}</span>
          </button>
        </div>
        {actionMsg && <div className="text-xs text-emerald-500 font-medium">{actionMsg}</div>}
        {actionErr && <div className="text-xs text-rose-500 font-medium">{actionErr}</div>}
      </form>

      <div className={`p-3.5 rounded-2xl border flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className={`px-3 py-1.5 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="">All Statuses</option>
            <option value="OPEN">OPEN</option>
            <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
            <option value="RESOLVED">RESOLVED</option>
          </select>
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className={`px-3 py-1.5 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="WARNING">WARNING</option>
            <option value="INFO">INFO</option>
          </select>
        </div>
        <button onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
          <RefreshCw className="w-3.5 h-3.5" />
        </button>
      </div>

      {loading && <LoadingSkeleton rows={5} />}
      {error && <ErrorState title="Alerts Error" message={error} onRetry={load} />}

      {!loading && !error && (
        <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  <th className="py-3 px-4 font-semibold">Severity</th>
                  <th className="py-3 px-3 font-semibold">Category</th>
                  <th className="py-3 px-3 font-semibold">Title &amp; Message</th>
                  <th className="py-3 px-3 font-semibold">User</th>
                  <th className="py-3 px-3 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/20">
                {alerts.length === 0 ? (
                  <tr>
                    <td colSpan={6} className={`py-8 text-center ${mutedText}`}>
                      <CheckCircle2 className="w-5 h-5 mx-auto mb-1 text-emerald-500" />
                      No matching operational alerts.
                    </td>
                  </tr>
                ) : (
                  alerts.map((a) => (
                    <tr key={a.alert_id}>
                      <td className="py-2.5 px-4">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${sevBadge(a.severity)}`}>
                          {a.severity}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px]">{a.category}</td>
                      <td className="py-2.5 px-3">
                        <div className={`font-semibold ${headText}`}>{a.title}</div>
                        <div className={`text-[11px] ${mutedText}`}>{a.message}</div>
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px]">
                        {a.user_id ? (
                          <button
                            onClick={() => onSelectUser(a.user_id!)}
                            className="text-[#2855B8] hover:underline font-semibold cursor-pointer"
                          >
                            {a.user_id}
                          </button>
                        ) : (
                          <span className={mutedText}>—</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px]">{a.status}</td>
                      <td className="py-2.5 px-4 text-right space-x-1.5 whitespace-nowrap">
                        {a.status === 'OPEN' && (
                          <button
                            disabled={updatingId === a.alert_id}
                            onClick={() => handleStatus(a.alert_id, 'ACKNOWLEDGED')}
                            className="px-2 py-1 rounded-md bg-amber-500/15 text-amber-500 hover:bg-amber-500/25 text-[11px] font-semibold cursor-pointer disabled:opacity-50"
                          >
                            Acknowledge
                          </button>
                        )}
                        {a.status !== 'RESOLVED' && (
                          <button
                            disabled={updatingId === a.alert_id}
                            onClick={() => handleStatus(a.alert_id, 'RESOLVED')}
                            className="px-2 py-1 rounded-md bg-emerald-500/15 text-emerald-500 hover:bg-emerald-500/25 text-[11px] font-semibold cursor-pointer disabled:opacity-50"
                          >
                            Resolve
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
