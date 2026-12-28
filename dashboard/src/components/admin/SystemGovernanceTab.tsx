import React, { useCallback, useEffect, useState } from 'react';
import { Bot, Cpu, Database, Download, HardDrive, RefreshCw, Shield, UserPlus } from 'lucide-react';
import {
  adminAccessApi,
  AdminAccessMeResponse,
  AdminGrantDurationTier,
  AdminGrantItem,
  adminUser360Api,
  AdminUser360SystemHealthResponse,
} from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';

interface SystemGovernanceTabProps {
  darkTheme: boolean;
}

export const SystemGovernanceTab: React.FC<SystemGovernanceTabProps> = ({ darkTheme }) => {
  const [health, setHealth] = useState<AdminUser360SystemHealthResponse | null>(null);
  const [actor, setActor] = useState<AdminAccessMeResponse | null>(null);
  const [grants, setGrants] = useState<AdminGrantItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Grant Form
  const [targetEmail, setTargetEmail] = useState('');
  const [durationTier, setDurationTier] = useState<AdminGrantDurationTier>('1_WEEK');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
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
      const [hl, meRes, grRes] = await Promise.all([
        adminUser360Api.getSystemHealth(),
        adminAccessApi.getMe().catch(() => null),
        adminAccessApi.listGrants().catch(() => ({ items: [], total_count: 0 })),
      ]);
      setHealth(hl);
      setActor(meRes);
      setGrants(grRes.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load system & governance telemetry.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleGrant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetEmail.trim()) return;
    setSubmitting(true);
    setActionMsg(null);
    setActionErr(null);
    try {
      await adminAccessApi.createGrant({
        email: targetEmail.trim(),
        duration_tier: durationTier,
        notes: notes.trim() || undefined,
      });
      setActionMsg(`Granted ${durationTier} admin access to ${targetEmail.trim()}.`);
      setTargetEmail('');
      setNotes('');
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to grant admin access.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRevoke = async (grantId: string, email: string) => {
    setActionMsg(null);
    setActionErr(null);
    try {
      await adminAccessApi.revokeGrant(grantId);
      setActionMsg(`Revoked admin access for ${email}.`);
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to revoke grant.');
    }
  };

  const exportAuditJson = () => {
    const events = health?.recent_audit_events || [];
    const blob = new Blob([JSON.stringify(events, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'admin_telemetry_audit.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState title="System & Governance Error" message={error} onRetry={load} />;

  return (
    <div className="space-y-5">
      {/* A) System Health Cards */}
      {health && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
          <div className={`p-4 rounded-2xl border min-w-0 overflow-hidden flex flex-col justify-between h-full ${cardBg}`}>
            <div className="flex items-center justify-between gap-2 min-w-0">
              <span className={`text-[11px] font-semibold uppercase truncate ${mutedText}`}>Database Status</span>
              <Database className="w-4 h-4 text-emerald-500 shrink-0" />
            </div>
            <div className={`text-lg font-bold mt-2 font-mono truncate ${headText}`}>{health.database_status}</div>
          </div>
          <div className={`p-4 rounded-2xl border min-w-0 overflow-hidden flex flex-col justify-between h-full ${cardBg}`}>
            <div className="flex items-center justify-between gap-2 min-w-0">
              <span className={`text-[11px] font-semibold uppercase truncate ${mutedText}`}>DB Pool</span>
              <HardDrive className="w-4 h-4 text-[#2855B8] shrink-0" />
            </div>
            <div className={`text-sm font-bold mt-2 font-mono tabular-nums truncate ${headText}`}>
              size {health.pool_metrics.pool_size ?? 0} • out {health.pool_metrics.checked_out ?? 0}
            </div>
          </div>
          <div className={`p-4 rounded-2xl border min-w-0 overflow-hidden flex flex-col justify-between h-full ${cardBg}`}>
            <div className="flex items-center justify-between gap-2 min-w-0">
              <span className={`text-[11px] font-semibold uppercase truncate ${mutedText}`}>Cache Entries</span>
              <Cpu className="w-4 h-4 text-cyan-500 shrink-0" />
            </div>
            <div className={`text-sm font-bold mt-2 font-mono tabular-nums truncate ${headText}`}>
              {health.cache_metrics.entries ?? health.cache_metrics.size ?? 0} cached
            </div>
          </div>
          <div className={`p-4 rounded-2xl border min-w-0 overflow-hidden flex flex-col justify-between h-full ${cardBg}`}>
            <div className="flex items-center justify-between">
              <span className={`text-[11px] font-semibold uppercase ${mutedText}`}>AI Provider</span>
              <Bot className="w-4 h-4 text-violet-500" />
            </div>
            <div className={`text-xs font-bold mt-2 font-mono truncate ${headText}`}>
              {health.ai_provider_mode} {health.ai_model_id ? `(${health.ai_model_id})` : ''}
            </div>
          </div>
        </div>
      )}

      {/* B) Admin Access Grants Panel */}
      <div className={`p-5 rounded-2xl border space-y-4 ${cardBg}`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Shield className="w-4 h-4 text-[#2855B8]" />
            <h3 className={`text-sm font-bold ${headText}`}>Admin Access Grants</h3>
            {actor && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-500 border border-amber-500/30">
                {actor.is_root_admin ? `Root Admin (${actor.email})` : `${actor.access_type} (${actor.email})`}
              </span>
            )}
          </div>
          <button onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>

        <form onSubmit={handleGrant} className="grid grid-cols-1 md:grid-cols-4 gap-2.5">
          <input
            type="email"
            required
            value={targetEmail}
            onChange={(e) => setTargetEmail(e.target.value)}
            placeholder="Delegate email..."
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          />
          <select
            value={durationTier}
            onChange={(e) => setDurationTier(e.target.value as AdminGrantDurationTier)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="1_WEEK">1 Week (1_WEEK)</option>
            <option value="4_WEEKS">4 Weeks (4_WEEKS)</option>
            <option value="6_WEEKS">6 Weeks (6_WEEKS)</option>
            <option value="PERMANENT">Permanent (PERMANENT)</option>
          </select>
          <input
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Optional notes..."
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          />
          <button
            type="submit"
            disabled={submitting}
            className="px-3 py-2 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <UserPlus className="w-3.5 h-3.5" />
            <span>{submitting ? 'Granting...' : 'Grant Admin Access'}</span>
          </button>
        </form>

        {actionMsg && <div className="text-xs text-emerald-500 font-medium">{actionMsg}</div>}
        {actionErr && <div className="text-xs text-rose-500 font-medium">{actionErr}</div>}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
              <tr>
                <th className="py-2.5 px-3 font-semibold">Email</th>
                <th className="py-2.5 px-3 font-semibold">Tier</th>
                <th className="py-2.5 px-3 font-semibold">Granted By</th>
                <th className="py-2.5 px-3 font-semibold">Granted At</th>
                <th className="py-2.5 px-3 font-semibold">Expires At</th>
                <th className="py-2.5 px-3 font-semibold">Status</th>
                <th className="py-2.5 px-3 font-semibold text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/20">
              {grants.length === 0 ? (
                <tr><td colSpan={7} className={`py-5 text-center ${mutedText}`}>No delegated admin grants recorded.</td></tr>
              ) : (
                grants.map((g) => {
                  const isRootRow = g.email.toLowerCase() === 'surajkrishnagowda1107@gmail.com';
                  const isPermanent = g.duration_tier === 'PERMANENT';
                  const isActive = g.effective_status === 'ACTIVE';
                  const canRevoke = isActive && !isRootRow && (!isPermanent || Boolean(actor?.can_revoke_permanent));

                  return (
                    <tr key={g.grant_id}>
                      <td className="py-2 px-3 font-mono font-semibold">{g.email}</td>
                      <td className="py-2 px-3 font-mono text-[11px]">{g.duration_tier}</td>
                      <td className={`py-2 px-3 font-mono text-[11px] ${mutedText}`}>{g.granted_by_email}</td>
                      <td className={`py-2 px-3 font-mono text-[11px] ${mutedText}`}>{g.granted_at}</td>
                      <td className={`py-2 px-3 font-mono text-[11px] ${mutedText}`}>{g.expires_at || 'Never'}</td>
                      <td className="py-2 px-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            g.effective_status === 'ACTIVE'
                              ? 'bg-emerald-500/15 text-emerald-500'
                              : g.effective_status === 'EXPIRED'
                              ? 'bg-amber-500/15 text-amber-500'
                              : 'bg-slate-500/15 text-slate-400'
                          }`}
                        >
                          {g.effective_status}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-right">
                        {!isRootRow && isActive && (
                          <button
                            disabled={!canRevoke}
                            title={
                              isPermanent && !actor?.can_revoke_permanent
                                ? 'Only root admin can revoke permanent access'
                                : 'Revoke admin access'
                            }
                            onClick={() => handleRevoke(g.grant_id, g.email)}
                            className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-rose-500/15 text-rose-500 hover:bg-rose-500/25 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                          >
                            Revoke
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* C) Admin Telemetry Audit Table */}
      <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
        <div className="px-4 py-3 border-b border-slate-700/20 flex items-center justify-between">
          <h3 className={`text-sm font-bold ${headText}`}>Admin Telemetry Audit (Latest 25)</h3>
          <button
            onClick={exportAuditJson}
            className={`px-2.5 py-1 rounded-lg border text-xs font-semibold flex items-center gap-1.5 cursor-pointer ${subBg}`}
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export JSON</span>
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
              <tr>
                <th className="py-2.5 px-4 font-semibold">Action</th>
                <th className="py-2.5 px-3 font-semibold">Admin User</th>
                <th className="py-2.5 px-3 font-semibold">Target User</th>
                <th className="py-2.5 px-3 font-semibold">Metadata</th>
                <th className="py-2.5 px-4 font-semibold">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/20">
              {(health?.recent_audit_events || []).length === 0 ? (
                <tr><td colSpan={5} className={`py-6 text-center ${mutedText}`}>No telemetry audit events recorded.</td></tr>
              ) : (
                health!.recent_audit_events.map((ev) => (
                  <tr key={ev.event_id}>
                    <td className="py-2 px-4 font-mono font-semibold text-[#2855B8]">{ev.action}</td>
                    <td className="py-2 px-3 font-mono text-[11px]">{ev.admin_user_id}</td>
                    <td className={`py-2 px-3 font-mono text-[11px] ${mutedText}`}>{ev.target_user_id || '—'}</td>
                    <td className={`py-2 px-3 font-mono text-[10px] max-w-xs truncate ${mutedText}`}>
                      {ev.meta_json ? JSON.stringify(ev.meta_json) : '—'}
                    </td>
                    <td className={`py-2 px-4 font-mono text-[11px] ${mutedText}`}>{ev.created_at}</td>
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
