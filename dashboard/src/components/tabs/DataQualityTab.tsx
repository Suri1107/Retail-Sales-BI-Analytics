import React, { useEffect, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import {
  ShieldCheck,
  ShieldAlert,
  CheckCircle2,
  Activity,
  AlertTriangle,
  Search,
} from 'lucide-react';
import { DataQualityMetric, DataQualityExceptionMetric } from '../../types';
import { apiService } from '../../services/api';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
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

interface DataQualityTabProps {
  refreshTrigger: number;
}

export const DataQualityTab: React.FC<DataQualityTabProps> = ({ refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const shouldReduceMotion = useReducedMotion();
  const [data, setData] = useState<DataQualityMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Quarantined exceptions state (Phase 3)
  const [exceptions, setExceptions] = useState<DataQualityExceptionMetric[]>([]);
  const [loadingExceptions, setLoadingExceptions] = useState<boolean>(false);
  const [errorExceptions, setErrorExceptions] = useState<string | null>(null);
  const [exceptionSearch, setExceptionSearch] = useState<string>('');

  const fetchQuality = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getDataQuality();
      setData(resp.items);
    } catch (err: any) {
      setError(
        err.response?.data?.detail ||
        err.message ||
        'Failed to load data quality audit metrics.'
      );
    } finally {
      setLoading(false);
    }
  };

  const fetchExceptions = async () => {
    if (!isAuthenticated) return;
    setLoadingExceptions(true);
    setErrorExceptions(null);
    try {
      const resp = await apiService.getExceptions(50);
      setExceptions(resp.items);
    } catch (err: any) {
      setErrorExceptions(
        err.response?.data?.detail ||
        err.message ||
        'Failed to load quarantined exception records.'
      );
    } finally {
      setLoadingExceptions(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchQuality();
      fetchExceptions();
    } else {
      setLoading(false);
      setLoadingExceptions(false);
    }
  }, [isAuthenticated, refreshTrigger]);

  if (authLoading || (isAuthenticated && loading)) {
    return <LoadingSkeleton rows={6} className="p-6" />;
  }

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Data Quality Audit Authentication Required"
        description="Please sign in to inspect Medallion 3-stage validation gates, conformed bitmask records, and quarantine audit logs."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState
          title="Data Quality Audit Error"
          message={error}
          onRetry={fetchQuality}
        />
      </div>
    );
  }

  if (!data || data.length === 0) {
    return (
      <div className="p-6">
        <EmptyState
          title="No Data Quality Logs Found"
          description="There are no data quality audit logs recorded for the active tenant."
        />
      </div>
    );
  }

  const primary = data[0];
  const totalStaged = primary.total_staged_records || 1;
  const passRate = (((totalStaged - primary.quarantined_records_count) / totalStaged) * 100).toFixed(2);

  // Quality validation gates breakdown
  const gatesData = [
    {
      gate: 'Missing Customer ID',
      count: primary.missing_customer_id_count,
      pct: ((primary.missing_customer_id_count / totalStaged) * 100).toFixed(1),
      note: 'Conformed to Guest Checkouts (customer_id = NULL)',
      fill: '#2855B8',
    },
    {
      gate: 'Missing Description',
      count: primary.missing_description_count,
      pct: ((primary.missing_description_count / totalStaged) * 100).toFixed(1),
      note: 'Conformed to NULL description',
      fill: '#25B8BA',
    },
    {
      gate: 'Zero Unit Price',
      count: primary.zero_unit_price_count,
      pct: ((primary.zero_unit_price_count / totalStaged) * 100).toFixed(1),
      note: 'Classified as Promotional / Internal Gift',
      fill: '#7657D6',
    },
    {
      gate: 'Negative Quantity',
      count: primary.negative_quantity_count,
      pct: ((primary.negative_quantity_count / totalStaged) * 100).toFixed(1),
      note: 'Reconciled to Credit Notes / Adjustments',
      fill: '#F59E0B',
    },
    {
      gate: 'Quarantined Records',
      count: primary.quarantined_records_count,
      pct: ((primary.quarantined_records_count / totalStaged) * 100).toFixed(1),
      note: 'Malformed control characters / critical failures',
      fill: '#EF4444',
    },
  ];

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-emerald-600" />
            Data Quality Audit & Quarantine Ledger
            <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
              Pipeline Health
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Automated 3-stage validation, bitmask conformance, and quarantine reconciliation
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs font-semibold text-emerald-700 bg-emerald-50 px-3 py-1.5 rounded-lg border border-emerald-200 shadow-sm">
          <Activity className="w-3.5 h-3.5 text-emerald-600" />
          <span>Health Score: {passRate}% Passed</span>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <AnimatedCard className="p-5 bg-white">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
            Total Staged Pipeline Records
          </p>
          <div className="mt-2 text-2xl font-bold text-slate-900 tracking-tight">
            <AnimatedCounter
              value={primary.total_staged_records}
              decimals={0}
              className="text-slate-900"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between text-xs">
            <span className="text-slate-500">Dataset Scope</span>
            <span className="font-mono text-[#2855B8] font-bold">{primary.dataset_id}</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
            Conformed Guest Checkouts
          </p>
          <div className="mt-2 text-2xl font-bold text-[#2855B8] tracking-tight">
            <AnimatedCounter
              value={primary.missing_customer_id_count}
              decimals={0}
              className="text-[#2855B8]"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between text-xs">
            <span className="text-slate-500">Handling</span>
            <span className="font-mono text-emerald-600 font-semibold">Preserved via NULL</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
            Quarantined Records
          </p>
          <div className="mt-2 text-2xl font-bold text-rose-600 tracking-tight">
            <AnimatedCounter
              value={primary.quarantined_records_count}
              decimals={0}
              className="text-rose-600"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between text-xs">
            <span className="text-slate-500">Quarantine Rate</span>
            <span className="font-mono text-rose-600 font-bold">
              {((primary.quarantined_records_count / totalStaged) * 100).toFixed(3)}%
            </span>
          </div>
        </AnimatedCard>
      </div>

      {/* Validation Gates Chart */}
      <AnimatedCard hoverEffect={false} className="p-5 bg-white">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 tracking-tight flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-600" />
              Medallion Ingestion Quality Gates
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Distribution of conformed anomalies and quarantined records
            </p>
          </div>
        </div>

        <div className="h-72 w-full">
          <AnimatedChartContainer>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={gatesData} margin={{ top: 10, right: 20, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                <XAxis dataKey="gate" stroke="#64748B" fontSize={11} tickLine={false} />
                <YAxis
                  stroke="#94A3B8"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                  tickFormatter={(val) => `${(val / 1000).toFixed(0)}k`}
                />
                <Tooltip
                  formatter={(val: any) => [`${Number(val).toLocaleString()} records`, 'Count']}
                  labelFormatter={(_label, payload) => payload[0]?.payload?.note || ''}
                  contentStyle={{
                    backgroundColor: '#FFFFFF',
                    border: '1px solid #E2E8F0',
                    borderRadius: '10px',
                  }}
                />
                <Bar
                  dataKey="count"
                  radius={[5, 5, 0, 0]}
                  isAnimationActive={!shouldReduceMotion}
                  animationBegin={140}
                  animationDuration={950}
                  animationEasing="ease-out"
                >
                  {gatesData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </AnimatedChartContainer>
        </div>
      </AnimatedCard>

      {/* Quality Gate Detailed Audit Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <AnimatedCard className="p-5 bg-white">
          <div className="flex items-center gap-2 mb-3">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <h3 className="text-sm font-bold text-slate-900">Conformance Policy & Integrity</h3>
          </div>
          <p className="text-xs text-slate-600 leading-relaxed mb-4">
            Under authoritative Medallion principles, commercial transactions with missing customer IDs
            are safely classified as guest checkouts rather than discarded.
            All 5,268 exact duplicate rows from raw Bronze are deterministically preserved using stable source indices.
          </p>
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs font-mono text-slate-700">
            <span>Deduplication Strategy: 100% Deterministic Fingerprint Parity</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white">
          <div className="flex items-center gap-2 mb-3">
            <ShieldAlert className="w-4 h-4 text-[#7657D6]" />
            <h3 className="text-sm font-bold text-slate-900">Quarantine & Security Guardrails</h3>
          </div>
          <p className="text-xs text-slate-600 leading-relaxed mb-4">
            Records containing unprintable ASCII control characters or invalid financial schemas
            are strictly segregated into the quarantine audit table, protecting Gold views from
            data corruption or analytical distortion.
          </p>
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs font-mono text-slate-700">
            <span>Active Upload Manifest: {primary.upload_id}</span>
          </div>
        </AnimatedCard>
      </div>

      {/* Quarantined Exceptions Audit Log (Phase 3) */}
      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-600" />
              <span className="text-sm font-bold text-slate-900">Quarantined Exceptions Audit Log</span>
              <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
                v_gold_data_quality_exceptions
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              Exact source records segregated by Medallion validation gates due to unprintable characters or corrupt schema
            </p>
          </div>

          <div className="flex items-center gap-3">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Filter by SKU, invoice, reason..."
                value={exceptionSearch}
                onChange={(e) => setExceptionSearch(e.target.value)}
                className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:border-rose-500 w-52"
              />
            </div>
            <span className="text-xs font-mono font-semibold text-rose-700 bg-rose-50 px-2.5 py-1 rounded-lg border border-rose-200">
              {exceptions.length} exceptions captured
            </span>
          </div>
        </div>

        {loadingExceptions ? (
          <div className="p-6">
            <LoadingSkeleton rows={4} />
          </div>
        ) : errorExceptions ? (
          <div className="p-4">
            <ErrorState title="Exceptions Audit Error" message={errorExceptions} onRetry={fetchExceptions} />
          </div>
        ) : exceptions.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-400">
            No quarantined exception records found.
          </div>
        ) : (
          <div className="overflow-x-auto max-h-[450px]">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                <tr>
                  <th className="py-3 px-4">Staging ID</th>
                  <th className="py-3 px-4">Row #</th>
                  <th className="py-3 px-4">Invoice No</th>
                  <th className="py-3 px-4">Stock Code</th>
                  <th className="py-3 px-4">Raw Description</th>
                  <th className="py-3 px-4 text-right">Raw Qty</th>
                  <th className="py-3 px-4 text-right">Raw Price</th>
                  <th className="py-3 px-4">Customer ID</th>
                  <th className="py-3 px-4">Quarantine Reason</th>
                  <th className="py-3 px-4">Staged Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {exceptions
                  .filter((exc) => {
                    if (!exceptionSearch) return true;
                    const q = exceptionSearch.toLowerCase();
                    return (
                      (exc.raw_stock_code && exc.raw_stock_code.toLowerCase().includes(q)) ||
                      (exc.raw_invoice_no && exc.raw_invoice_no.toLowerCase().includes(q)) ||
                      (exc.quarantine_reason && exc.quarantine_reason.toLowerCase().includes(q)) ||
                      (exc.raw_description && exc.raw_description.toLowerCase().includes(q))
                    );
                  })
                  .map((exc) => (
                    <tr key={exc.staging_row_id} className="hover:bg-rose-50/20 transition-colors">
                      <td className="py-2.5 px-4 font-mono font-bold text-slate-900">#{exc.staging_row_id}</td>
                      <td className="py-2.5 px-4 font-mono text-slate-500">{exc.source_row_index}</td>
                      <td className="py-2.5 px-4 font-mono text-slate-700">{exc.raw_invoice_no || '—'}</td>
                      <td className="py-2.5 px-4 font-mono font-bold text-rose-700">{exc.raw_stock_code || '—'}</td>
                      <td className="py-2.5 px-4 text-slate-800 max-w-xs truncate font-mono text-[11px]">
                        {exc.raw_description || '<EMPTY>'}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-700">{exc.raw_quantity || '—'}</td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-700">{exc.raw_unit_price || '—'}</td>
                      <td className="py-2.5 px-4 font-mono text-slate-600">{exc.raw_customer_id || '<NULL>'}</td>
                      <td className="py-2.5 px-4">
                        <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-rose-100 text-rose-800 border border-rose-200">
                          {exc.quarantine_reason || 'VALIDATION_FAILED'}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 font-mono text-slate-400 text-[11px] whitespace-nowrap">
                        {exc.staged_at ? exc.staged_at.replace('T', ' ').slice(0, 19) : '—'}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}
      </AnimatedCard>
    </AnimatedPage>
  );
};
