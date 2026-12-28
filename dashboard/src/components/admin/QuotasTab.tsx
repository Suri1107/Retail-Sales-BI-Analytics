import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw, Save, ShieldAlert } from 'lucide-react';
import { adminOpsApi, AdminQuotaItem } from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';

interface QuotasTabProps {
  darkTheme: boolean;
  onSelectUser: (userId: string) => void;
}

export const QuotasTab: React.FC<QuotasTabProps> = ({ darkTheme, onSelectUser }) => {
  const [quotas, setQuotas] = useState<AdminQuotaItem[]>([]);
  const [drafts, setDrafts] = useState<Record<string, AdminQuotaItem>>({});
  const [savingId, setSavingId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminOpsApi.listQuotas();
      setQuotas(res.items);
      const map: Record<string, AdminQuotaItem> = {};
      for (const q of res.items) map[q.user_id] = { ...q };
      setDrafts(map);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load workspace quotas.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const updateDraft = (uid: string, patch: Partial<AdminQuotaItem>) => {
    setDrafts((prev) => ({
      ...prev,
      [uid]: { ...prev[uid], ...patch },
    }));
  };

  const handleSave = async (uid: string, overrideSuspended?: boolean) => {
    const d = drafts[uid];
    if (!d) return;
    setSavingId(uid);
    setMsg(null);
    setActionErr(null);
    try {
      const nextSuspended = overrideSuspended !== undefined ? overrideSuspended : d.is_suspended;
      await adminOpsApi.updateQuota(uid, {
        max_datasets: Number(d.max_datasets),
        max_storage_mb: Number(d.max_storage_mb),
        daily_ai_limit: Number(d.daily_ai_limit),
        is_suspended: nextSuspended,
        suspension_reason: nextSuspended ? (d.suspension_reason || 'Admin action') : undefined,
      });
      setMsg(`Updated quota for ${d.email || uid}.`);
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to update workspace quota.');
    } finally {
      setSavingId(null);
    }
  };

  if (loading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState title="Quotas Error" message={error} onRetry={load} />;

  return (
    <div className="space-y-4">
      <div className={`p-4 rounded-2xl border flex flex-wrap items-center justify-between gap-2 ${cardBg}`}>
        <div className="flex items-center gap-2 min-w-0">
          <ShieldAlert className="w-4 h-4 text-[#2855B8] shrink-0" />
          <span className={`text-sm font-bold truncate ${headText}`}>Per-User Workspace Quotas &amp; Suspension</span>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {msg && <span className="text-xs text-emerald-500 font-medium">{msg}</span>}
          {actionErr && <span className="text-xs text-rose-500 font-medium">{actionErr}</span>}
          <button onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
              <tr>
                <th className="py-3 px-4 font-semibold">User</th>
                <th className="py-3 px-3 font-semibold">Tenant</th>
                <th className="py-3 px-3 font-semibold">Max Datasets</th>
                <th className="py-3 px-3 font-semibold">Max Storage (MB)</th>
                <th className="py-3 px-3 font-semibold text-right">Used (MB)</th>
                <th className="py-3 px-3 font-semibold">Daily AI Limit</th>
                <th className="py-3 px-3 font-semibold">Status</th>
                <th className="py-3 px-4 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/20">
              {quotas.map((q) => {
                const d = drafts[q.user_id] || q;
                return (
                  <tr key={q.user_id}>
                    <td className="py-2.5 px-4">
                      <button
                        onClick={() => onSelectUser(q.user_id)}
                        className="font-mono text-[#2855B8] hover:underline font-semibold cursor-pointer text-left"
                      >
                        {q.email || q.user_id}
                      </button>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px]">{q.tenant_id}</td>
                    <td className="py-2.5 px-3">
                      <input
                        type="number"
                        min={1}
                        value={d.max_datasets}
                        onChange={(e) => updateDraft(q.user_id, { max_datasets: Number(e.target.value) })}
                        className={`w-20 px-2 py-1 rounded border text-xs font-mono ${subBg}`}
                      />
                    </td>
                    <td className="py-2.5 px-3">
                      <input
                        type="number"
                        min={10}
                        value={d.max_storage_mb}
                        onChange={(e) => updateDraft(q.user_id, { max_storage_mb: Number(e.target.value) })}
                        className={`w-24 px-2 py-1 rounded border text-xs font-mono ${subBg}`}
                      />
                    </td>
                    <td className={`py-2.5 px-3 text-right font-mono ${mutedText}`}>{q.used_storage_mb.toFixed(2)}</td>
                    <td className="py-2.5 px-3">
                      <input
                        type="number"
                        min={1}
                        value={d.daily_ai_limit}
                        onChange={(e) => updateDraft(q.user_id, { daily_ai_limit: Number(e.target.value) })}
                        className={`w-20 px-2 py-1 rounded border text-xs font-mono ${subBg}`}
                      />
                    </td>
                    <td className="py-2.5 px-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          q.is_suspended
                            ? 'bg-rose-500/15 text-rose-500 border border-rose-500/30'
                            : 'bg-emerald-500/15 text-emerald-500 border border-emerald-500/30'
                        }`}
                      >
                        {q.is_suspended ? 'SUSPENDED' : 'ACTIVE'}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-right space-x-1.5 whitespace-nowrap">
                      <button
                        disabled={savingId === q.user_id}
                        onClick={() => handleSave(q.user_id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[#2855B8] hover:bg-[#1E4496] text-white text-[11px] font-semibold cursor-pointer disabled:opacity-50"
                      >
                        <Save className="w-3 h-3" />
                        <span>Save</span>
                      </button>
                      <button
                        disabled={savingId === q.user_id}
                        onClick={() => handleSave(q.user_id, !q.is_suspended)}
                        className={`px-2.5 py-1 rounded-md text-[11px] font-semibold cursor-pointer disabled:opacity-50 ${
                          q.is_suspended
                            ? 'bg-emerald-500/15 text-emerald-500 hover:bg-emerald-500/25'
                            : 'bg-rose-500/15 text-rose-500 hover:bg-rose-500/25'
                        }`}
                      >
                        {q.is_suspended ? 'Unsuspend' : 'Suspend'}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
