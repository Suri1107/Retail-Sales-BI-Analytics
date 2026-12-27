import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, RefreshCw } from 'lucide-react';
import { adminUser360Api, UserDatasetSummaryItem } from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';

interface DataQualityAlertsTabProps {
  darkTheme: boolean;
  onSelectUser: (userId: string) => void;
}

export const DataQualityAlertsTab: React.FC<DataQualityAlertsTabProps> = ({ darkTheme, onSelectUser }) => {
  const [alerts, setAlerts] = useState<UserDatasetSummaryItem[]>([]);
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
      const res = await adminUser360Api.listDatasets({ quarantined_only: true, limit: 200, offset: 0 });
      const sorted = [...res.items].sort((a, b) => b.quarantine_row_count - a.quarantine_row_count);
      setAlerts(sorted);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load data quality alerts.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const getSeverity = (qCount: number, rawCount: number) => {
    const pct = rawCount > 0 ? (qCount / rawCount) * 100 : 0;
    if (qCount >= 100 || pct >= 5) return { label: 'HIGH', cls: 'bg-rose-500/15 text-rose-500 border-rose-500/30' };
    if (qCount >= 20 || pct >= 1) return { label: 'MEDIUM', cls: 'bg-amber-500/15 text-amber-500 border-amber-500/30' };
    return { label: 'LOW', cls: 'bg-sky-500/15 text-sky-400 border-sky-500/30' };
  };

  return (
    <div className="space-y-4">
      <div className={`p-4 rounded-2xl border flex items-center justify-between ${cardBg}`}>
        <div className="flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-500" />
          <span className={`text-sm font-bold ${headText}`}>Quarantined Dataset Alerts</span>
          <span className={`text-xs font-mono ${mutedText}`}>({alerts.length} datasets with anomalies)</span>
        </div>
        <button onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
          <RefreshCw className="w-3.5 h-3.5" />
        </button>
      </div>

      {loading && <LoadingSkeleton rows={5} />}
      {error && <ErrorState title="Data Quality Alerts Error" message={error} onRetry={load} />}

      {!loading && !error && alerts.length === 0 && (
        <div className={`p-8 rounded-2xl border text-center space-y-2 ${cardBg}`}>
          <CheckCircle2 className="w-7 h-7 mx-auto text-emerald-500" />
          <div className={`text-sm font-bold ${headText}`}>100% Clean Across Captured Snapshots</div>
          <p className={`text-xs ${mutedText}`}>No datasets currently report quarantined records.</p>
        </div>
      )}

      {!loading && !error && alerts.length > 0 && (
        <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  <th className="py-3 px-4 font-semibold">Severity</th>
                  <th className="py-3 px-3 font-semibold">Dataset</th>
                  <th className="py-3 px-3 font-semibold">Owner (Click for 360°)</th>
                  <th className="py-3 px-3 font-semibold text-right">Quarantined</th>
                  <th className="py-3 px-3 font-semibold text-right">Raw Rows</th>
                  <th className="py-3 px-4 font-semibold">Captured</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/20">
                {alerts.map((a) => {
                  const sev = getSeverity(a.quarantine_row_count, a.raw_row_count);
                  return (
                    <tr
                      key={a.snapshot_id}
                      onClick={() => onSelectUser(a.user_id)}
                      className={`cursor-pointer ${darkTheme ? 'hover:bg-slate-800/50' : 'hover:bg-slate-50'}`}
                    >
                      <td className="py-2.5 px-4">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${sev.cls}`}>
                          {sev.label}
                        </span>
                      </td>
                      <td className="py-2.5 px-3">
                        <div className={`font-semibold ${headText}`}>{a.filename}</div>
                        <div className={`text-[10px] font-mono ${mutedText}`}>{a.dataset_version_id}</div>
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[#2855B8] font-semibold">
                        {a.email || a.user_id}
                      </td>
                      <td className="py-2.5 px-3 text-right font-mono font-bold text-amber-500">
                        {a.quarantine_row_count.toLocaleString()}
                      </td>
                      <td className="py-2.5 px-3 text-right font-mono">{a.raw_row_count.toLocaleString()}</td>
                      <td className={`py-2.5 px-4 font-mono text-[11px] ${mutedText}`}>{a.captured_at}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
