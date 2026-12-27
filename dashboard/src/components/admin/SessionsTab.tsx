import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { adminUser360Api, UserAuthSessionItem } from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';

interface SessionsTabProps {
  darkTheme: boolean;
  onSelectUser: (userId: string) => void;
}

export const SessionsTab: React.FC<SessionsTabProps> = ({ darkTheme, onSelectUser }) => {
  const [sessions, setSessions] = useState<UserAuthSessionItem[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [logoutReason, setLogoutReason] = useState('');
  const [activeOnly, setActiveOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminUser360Api.listSessions({
        logout_reason: logoutReason || undefined,
        active_only: activeOnly,
        limit: 100,
        offset: 0,
      });
      setSessions(res.items);
      setTotalCount(res.total_count);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load sessions.');
    } finally {
      setLoading(false);
    }
  }, [activeOnly, logoutReason]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-4">
      <div className={`p-4 rounded-2xl border flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={logoutReason}
            onChange={(e) => setLogoutReason(e.target.value)}
            className={`px-3 py-1.5 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="">All Logout Reasons</option>
            <option value="MANUAL">MANUAL</option>
            <option value="EXPIRED">EXPIRED</option>
            <option value="REVOKED">REVOKED</option>
            <option value="UNKNOWN">UNKNOWN</option>
          </select>
          <label className="flex items-center gap-2 text-xs font-medium cursor-pointer select-none">
            <input
              type="checkbox"
              checked={activeOnly}
              onChange={(e) => setActiveOnly(e.target.checked)}
              className="rounded border-slate-400"
            />
            <span>Active Sessions Only</span>
          </label>
        </div>
        <div className="flex items-center gap-2">
          <span className={`text-xs font-mono ${mutedText}`}>{totalCount} sessions</span>
          <button onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {loading && <LoadingSkeleton rows={6} />}
      {error && <ErrorState title="Sessions Error" message={error} onRetry={load} />}

      {!loading && !error && (
        <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  <th className="py-3 px-4 font-semibold">User</th>
                  <th className="py-3 px-3 font-semibold">Tenant / Workspace</th>
                  <th className="py-3 px-3 font-semibold">Signed In</th>
                  <th className="py-3 px-3 font-semibold">Signed Out</th>
                  <th className="py-3 px-3 font-semibold text-right">Duration</th>
                  <th className="py-3 px-3 font-semibold">Reason</th>
                  <th className="py-3 px-3 font-semibold">IP Prefix</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/20">
                {sessions.length === 0 ? (
                  <tr><td colSpan={7} className={`py-8 text-center ${mutedText}`}>No sessions recorded.</td></tr>
                ) : (
                  sessions.map((s) => (
                    <tr
                      key={s.session_id}
                      onClick={() => onSelectUser(s.user_id)}
                      className={`cursor-pointer ${darkTheme ? 'hover:bg-slate-800/50' : 'hover:bg-slate-50'}`}
                    >
                      <td className="py-2.5 px-4 font-mono text-[#2855B8] font-semibold">
                        {s.email || s.user_id}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px]">{s.workspace_id || s.tenant_id}</td>
                      <td className="py-2.5 px-3 font-mono text-[11px] whitespace-nowrap">{s.signed_in_at}</td>
                      <td className={`py-2.5 px-3 font-mono text-[11px] whitespace-nowrap ${mutedText}`}>
                        {s.signed_out_at || 'Active'}
                      </td>
                      <td className="py-2.5 px-3 text-right font-mono">
                        {s.duration_seconds !== null ? `${s.duration_seconds}s` : '—'}
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-slate-500/15">{s.logout_reason}</span>
                      </td>
                      <td className={`py-2.5 px-3 font-mono text-[11px] ${mutedText}`}>{s.ip_prefix || '—'}</td>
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
