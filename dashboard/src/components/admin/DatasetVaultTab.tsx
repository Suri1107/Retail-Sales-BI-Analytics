import React, { useCallback, useEffect, useState } from 'react';
import { FileSpreadsheet, RefreshCw, Search } from 'lucide-react';
import { adminUser360Api, UserDatasetSummaryItem } from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';

interface DatasetVaultTabProps {
  darkTheme: boolean;
  onSelectUser: (userId: string) => void;
}

export const DatasetVaultTab: React.FC<DatasetVaultTabProps> = ({ darkTheme, onSelectUser }) => {
  const [datasets, setDatasets] = useState<UserDatasetSummaryItem[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [search, setSearch] = useState('');
  const [quarantinedOnly, setQuarantinedOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminUser360Api.listDatasets({
        search: search || undefined,
        quarantined_only: quarantinedOnly,
        limit: 100,
        offset: 0,
      });
      setDatasets(res.items);
      setTotalCount(res.total_count);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load Dataset Vault.');
    } finally {
      setLoading(false);
    }
  }, [quarantinedOnly, search]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-4">
      <div className={`p-4 rounded-2xl border flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
        <div className="flex flex-wrap items-center gap-3 flex-1">
          <div className={`flex items-center gap-2 px-3 py-1.5 rounded-lg border min-w-[220px] flex-1 max-w-sm ${subBg}`}>
            <Search className={`w-3.5 h-3.5 ${mutedText}`} />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search filename, version ID, owner email..."
              className="bg-transparent text-xs outline-none w-full"
            />
          </div>
          <label className="flex items-center gap-2 text-xs font-medium cursor-pointer select-none">
            <input
              type="checkbox"
              checked={quarantinedOnly}
              onChange={(e) => setQuarantinedOnly(e.target.checked)}
              className="rounded border-slate-400"
            />
            <span>Quarantined Rows &gt; 0</span>
          </label>
        </div>
        <div className="flex items-center gap-2">
          <span className={`text-xs font-mono ${mutedText}`}>{totalCount} snapshots</span>
          <button onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {loading && <LoadingSkeleton rows={6} />}
      {error && <ErrorState title="Dataset Vault Error" message={error} onRetry={load} />}

      {!loading && !error && (
        <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  <th className="py-3 px-4 font-semibold">Filename</th>
                  <th className="py-3 px-3 font-semibold">Owner</th>
                  <th className="py-3 px-3 font-semibold">Tenant</th>
                  <th className="py-3 px-3 font-semibold">Format</th>
                  <th className="py-3 px-3 font-semibold text-right">Raw</th>
                  <th className="py-3 px-3 font-semibold text-right">Silver</th>
                  <th className="py-3 px-3 font-semibold text-right">Quarantine</th>
                  <th className="py-3 px-3 font-semibold text-right">Revenue (GBP)</th>
                  <th className="py-3 px-4 font-semibold">Captured</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/20">
                {datasets.length === 0 ? (
                  <tr><td colSpan={9} className={`py-8 text-center ${mutedText}`}>No dataset snapshots found.</td></tr>
                ) : (
                  datasets.map((d) => (
                    <tr key={d.snapshot_id} className={darkTheme ? 'hover:bg-slate-800/40' : 'hover:bg-slate-50'}>
                      <td className="py-2.5 px-4">
                        <div className="flex items-center gap-1.5 font-semibold">
                          <FileSpreadsheet className="w-3.5 h-3.5 text-[#2855B8]" />
                          <span>{d.filename}</span>
                        </div>
                        <div className={`text-[10px] font-mono ${mutedText}`}>{d.dataset_version_id}</div>
                      </td>
                      <td className="py-2.5 px-3">
                        <button
                          onClick={() => onSelectUser(d.user_id)}
                          className="font-mono text-[#2855B8] hover:underline font-semibold cursor-pointer text-left"
                        >
                          {d.email || d.user_id}
                        </button>
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px]">{d.tenant_id}</td>
                      <td className="py-2.5 px-3 font-mono text-[11px]">{d.file_format}</td>
                      <td className="py-2.5 px-3 text-right font-mono">{d.raw_row_count.toLocaleString()}</td>
                      <td className="py-2.5 px-3 text-right font-mono text-emerald-500">{d.silver_row_count.toLocaleString()}</td>
                      <td className="py-2.5 px-3 text-right font-mono text-amber-500">{d.quarantine_row_count.toLocaleString()}</td>
                      <td className="py-2.5 px-3 text-right font-mono font-semibold">
                        £{d.total_revenue_gbp.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </td>
                      <td className={`py-2.5 px-4 font-mono text-[11px] ${mutedText}`}>{d.captured_at}</td>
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
