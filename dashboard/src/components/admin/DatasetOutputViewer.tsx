import React, { useCallback, useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Database, FileSpreadsheet, PoundSterling, ShoppingCart, Table2, Users } from 'lucide-react';
import {
  AdminDatasetOutputSnapshotResponse,
  adminUser360Api,
} from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { useChartAnimationProps } from '../../utils/chartAnimation';

interface DatasetOutputViewerProps {
  userId: string;
  datasetVersionId: string;
  darkTheme?: boolean;
}

export const DatasetOutputViewer: React.FC<DatasetOutputViewerProps> = ({
  userId,
  datasetVersionId,
  darkTheme = false,
}) => {
  const chartAnim = useChartAnimationProps();
  const [snapshot, setSnapshot] = useState<AdminDatasetOutputSnapshotResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [inspectorTab, setInspectorTab] = useState<'samples' | 'schema'>('samples');

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const loadSnapshot = useCallback(async () => {
    if (!userId || !datasetVersionId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await adminUser360Api.getUserDatasetOutput(userId, datasetVersionId);
      setSnapshot(data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load dataset snapshot.');
    } finally {
      setLoading(false);
    }
  }, [datasetVersionId, userId]);

  useEffect(() => {
    loadSnapshot();
  }, [loadSnapshot]);

  if (loading) return <LoadingSkeleton rows={5} />;
  if (error) return <ErrorState title="Dataset Snapshot Error" message={error} onRetry={loadSnapshot} />;
  if (!snapshot) {
    return (
      <div className={`p-6 rounded-xl border text-center text-xs ${subBg}`}>
        No snapshot data available for this dataset version.
      </div>
    );
  }

  const kpi = snapshot.kpi_summary_json || {};
  const revGbp = Number(kpi.total_revenue_gbp ?? snapshot.total_revenue_gbp ?? 0);
  const totalOrders = Number(kpi.total_orders ?? 0);
  const totalCustomers = Number(kpi.total_customers ?? 0);
  const avgOrderVal = Number(kpi.average_order_value_gbp ?? (totalOrders > 0 ? revGbp / totalOrders : 0));
  const series = snapshot.chart_payload_json?.monthly_revenue_series || [];
  const sampleRows = snapshot.sample_rows_json || [];
  const schemaCols = snapshot.schema_json || [];
  const sampleHeaders = sampleRows.length > 0 ? Object.keys(sampleRows[0]) : [];

  return (
    <div className="space-y-4">
      <div className={`p-3.5 rounded-xl border flex flex-wrap items-center justify-between gap-2 text-xs ${subBg}`}>
        <div className="flex items-center gap-2">
          <FileSpreadsheet className="w-4 h-4 text-[#2855B8]" />
          <span className={`font-bold ${headText}`}>{snapshot.filename}</span>
          <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-400 font-mono text-[10px]">
            {snapshot.file_format}
          </span>
        </div>
        <div className={`font-mono text-[11px] ${mutedText}`}>
          {snapshot.date_range_start || '—'} to {snapshot.date_range_end || '—'} • Captured {snapshot.captured_at}
        </div>
      </div>

      {/* KPI Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 items-stretch">
        {[
          {
            label: 'Revenue (GBP)',
            num: revGbp,
            prefix: '£',
            decimals: 2,
            title: `£${revGbp.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
            icon: <PoundSterling className="w-3.5 h-3.5 text-emerald-500 shrink-0" />,
          },
          {
            label: 'Total Orders',
            num: totalOrders,
            prefix: '',
            decimals: 0,
            title: totalOrders.toLocaleString(),
            icon: <ShoppingCart className="w-3.5 h-3.5 text-[#2855B8] shrink-0" />,
          },
          {
            label: 'Customers',
            num: totalCustomers,
            prefix: '',
            decimals: 0,
            title: totalCustomers.toLocaleString(),
            icon: <Users className="w-3.5 h-3.5 text-cyan-500 shrink-0" />,
          },
          {
            label: 'Avg Order Value',
            num: avgOrderVal,
            prefix: '£',
            decimals: 2,
            title: `£${avgOrderVal.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
            icon: <PoundSterling className="w-3.5 h-3.5 text-violet-500 shrink-0" />,
          },
        ].map((item, idx) => (
          <div key={idx} className={`p-3 rounded-xl border min-w-0 overflow-hidden flex flex-col justify-between h-full ${cardBg}`}>
            <div className="flex items-center justify-between gap-1 min-w-0">
              <span className={`text-[10px] font-semibold uppercase tracking-wider truncate ${mutedText}`}>{item.label}</span>
              {item.icon}
            </div>
            <div className={`text-sm xl:text-base font-bold mt-1.5 font-mono tabular-nums truncate ${headText}`} title={item.title}>
              <AnimatedCounter value={item.num} prefix={item.prefix} decimals={item.decimals} />
            </div>
          </div>
        ))}

        {/* 5th KPI Card: Raw / Silver / Quarantined (3-part readable breakdown, never truncated) */}
        <div className={`p-3 rounded-xl border min-w-0 overflow-hidden flex flex-col justify-between h-full col-span-2 sm:col-span-1 ${cardBg}`}>
          <div className="flex items-center justify-between gap-1 min-w-0">
            <span className={`text-[10px] font-semibold uppercase tracking-wider truncate ${mutedText}`}>
              Raw / Silver / Quar.
            </span>
            <Database className="w-3.5 h-3.5 text-amber-500 shrink-0" />
          </div>
          <div className="grid grid-cols-3 gap-1.5 mt-1.5">
            <div className="min-w-0">
              <div className={`text-[9px] uppercase font-semibold ${mutedText}`}>Raw</div>
              <div className={`text-xs font-bold font-mono tabular-nums ${headText}`}>
                <AnimatedCounter value={snapshot.raw_row_count} />
              </div>
            </div>
            <div className="min-w-0">
              <div className={`text-[9px] uppercase font-semibold ${mutedText}`}>Silver</div>
              <div className="text-xs font-bold font-mono tabular-nums text-emerald-500">
                <AnimatedCounter value={snapshot.silver_row_count} />
              </div>
            </div>
            <div className="min-w-0">
              <div className={`text-[9px] uppercase font-semibold ${mutedText}`}>Quar.</div>
              <div className="text-xs font-bold font-mono tabular-nums text-amber-500">
                <AnimatedCounter value={snapshot.quarantine_row_count} />
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Recharts Visualizations from chart_payload_json.monthly_revenue_series */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className={`p-4 rounded-xl border ${cardBg}`}>
          <h4 className={`text-xs font-bold mb-3 ${headText}`}>Monthly Net Revenue Trend (GBP)</h4>
          <div className="h-52">
            {series.length === 0 ? (
              <div className={`h-full flex items-center justify-center text-xs ${mutedText}`}>No monthly revenue series captured.</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={series} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#e2e8f0'} />
                  <XAxis dataKey="label" tick={{ fontSize: 10, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                  <YAxis tick={{ fontSize: 10, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: darkTheme ? '#0f172a' : '#ffffff',
                      borderColor: darkTheme ? '#334155' : '#e2e8f0',
                      borderRadius: 8,
                      fontSize: 11,
                    }}
                  />
                  <Area type="monotone" dataKey="net_revenue" name="Net Revenue (£)" stroke="#2855B8" fill="#2855B8" fillOpacity={0.18} {...chartAnim} />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className={`p-4 rounded-xl border ${cardBg}`}>
          <h4 className={`text-xs font-bold mb-3 ${headText}`}>Monthly Commercial Orders</h4>
          <div className="h-52">
            {series.length === 0 ? (
              <div className={`h-full flex items-center justify-center text-xs ${mutedText}`}>No monthly orders series captured.</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={series} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#e2e8f0'} />
                  <XAxis dataKey="label" tick={{ fontSize: 10, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                  <YAxis tick={{ fontSize: 10, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: darkTheme ? '#0f172a' : '#ffffff',
                      borderColor: darkTheme ? '#334155' : '#e2e8f0',
                      borderRadius: 8,
                      fontSize: 11,
                    }}
                  />
                  <Bar dataKey="orders" name="Orders" fill="#25B8BA" radius={[4, 4, 0, 0]} {...chartAnim} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Tabbed Schema & Sample Rows Inspector */}
      <div className={`rounded-xl border overflow-hidden ${cardBg}`}>
        <div className={`px-4 py-2.5 border-b flex items-center justify-between gap-2 ${darkTheme ? 'border-slate-800 bg-slate-800/40' : 'border-slate-200 bg-slate-50'}`}>
          <div className="flex items-center gap-2">
            <Table2 className="w-4 h-4 text-[#2855B8]" />
            <button
              onClick={() => setInspectorTab('samples')}
              className={`px-2.5 py-1 rounded-md text-xs font-semibold cursor-pointer ${
                inspectorTab === 'samples' ? 'bg-[#2855B8] text-white' : mutedText
              }`}
            >
              Sample Rows ({sampleRows.length} / 25 max)
            </button>
            <button
              onClick={() => setInspectorTab('schema')}
              className={`px-2.5 py-1 rounded-md text-xs font-semibold cursor-pointer ${
                inspectorTab === 'schema' ? 'bg-[#2855B8] text-white' : mutedText
              }`}
            >
              Exact Schema ({schemaCols.length})
            </button>
          </div>
        </div>

        {inspectorTab === 'schema' ? (
          <div className="overflow-x-auto max-h-64">
            <table className="w-full text-left text-xs">
              <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  <th className="py-2 px-4 font-semibold">Column</th>
                  <th className="py-2 px-4 font-semibold">SQL Type</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/20">
                {schemaCols.length === 0 ? (
                  <tr>
                    <td colSpan={2} className={`py-6 text-center ${mutedText}`}>No schema metadata recorded.</td>
                  </tr>
                ) : (
                  schemaCols.map((c, idx) => (
                    <tr key={idx}>
                      <td className="py-2 px-4 font-mono font-semibold">{c.column}</td>
                      <td className={`py-2 px-4 font-mono ${mutedText}`}>{c.type}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="overflow-x-auto max-h-72">
            <table className="w-full text-left text-[11px]">
              <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  {sampleHeaders.map((h) => (
                    <th key={h} className="py-2 px-3 font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/20">
                {sampleRows.length === 0 ? (
                  <tr>
                    <td colSpan={Math.max(sampleHeaders.length, 1)} className={`py-6 text-center ${mutedText}`}>
                      No sample rows recorded.
                    </td>
                  </tr>
                ) : (
                  sampleRows.map((row, idx) => (
                    <tr key={idx}>
                      {sampleHeaders.map((h) => (
                        <td key={h} className="py-1.5 px-3 font-mono whitespace-nowrap">
                          {row[h] === null || row[h] === undefined ? '—' : String(row[h])}
                        </td>
                      ))}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
