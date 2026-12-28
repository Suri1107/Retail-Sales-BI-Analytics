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
  PieChart,
  Pie,
  Legend,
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
        description="Please log in to inspect Medallion 3-stage validation gates, conformed bitmask records, and quarantine audit logs."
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
  const validRecords = Math.max(0, primary.total_staged_records - primary.quarantined_records_count);
  const passRate = ((validRecords / totalStaged) * 100).toFixed(2);
  const missingValuesCount = primary.missing_customer_id_count + primary.missing_description_count;
  const fieldCompletenessPct = (
    ((totalStaged * 2 - missingValuesCount) / (totalStaged * 2)) *
    100
  ).toFixed(2);
  const totalAnomalies =
    primary.missing_customer_id_count +
    primary.missing_description_count +
    primary.zero_unit_price_count +
    primary.negative_quantity_count +
    primary.quarantined_records_count;
  const isLegacyBronze =
    primary.tenant_id === 'TENANT_DEFAULT' && primary.upload_id === 'UPL_LEGACY_BRONZE_001';

  const donutData = [
    { name: 'Valid Records', value: validRecords, fill: '#10B981' },
    { name: 'Quarantined Records', value: primary.quarantined_records_count, fill: '#EF4444' },
  ].filter((d) => d.value > 0 || d.name === 'Valid Records');

  const formatCountTick = (val: number): string => {
    if (val >= 1000) return `${(val / 1000).toFixed(val % 1000 === 0 ? 0 : 1)}k`;
    return Math.round(val).toLocaleString();
  };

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
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 items-stretch">
        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
            Total Staged Records
          </p>
          <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tracking-tight tabular-nums leading-tight">
            <AnimatedCounter
              value={primary.total_staged_records}
              decimals={0}
              className="text-slate-900"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Valid / Dataset</span>
            <span className="font-mono text-emerald-600 font-bold tabular-nums">
              {validRecords.toLocaleString()} ({passRate}%)
            </span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
            Missing Values (Conformed)
          </p>
          <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#2855B8] tracking-tight tabular-nums leading-tight">
            <AnimatedCounter
              value={missingValuesCount}
              decimals={0}
              className="text-[#2855B8]"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Field Completeness</span>
            <span className="font-mono text-emerald-600 font-semibold tabular-nums">{fieldCompletenessPct}%</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
            Invalid / Quarantined
          </p>
          <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-rose-600 tracking-tight tabular-nums leading-tight">
            <AnimatedCounter
              value={primary.quarantined_records_count}
              decimals={0}
              className="text-rose-600"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Quarantine Rate</span>
            <span className="font-mono text-rose-600 font-bold tabular-nums">
              {((primary.quarantined_records_count / totalStaged) * 100).toFixed(3)}%
            </span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
            Duplicates &amp; Completeness
          </p>
          <div className="mt-2 text-2xl font-bold text-[#7657D6] tracking-tight">
            <AnimatedCounter
              value={Number(passRate)}
              suffix="%"
              decimals={2}
              className="text-[#7657D6]"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between text-xs">
            <span className="text-slate-500">Duplicates Policy</span>
            <span className="font-mono text-slate-700 font-semibold">
              {isLegacyBronze ? '5,268 Preserved' : 'Fingerprint Parity'}
            </span>
          </div>
        </AnimatedCard>
      </div>

      {/* Validation Donut & Anomaly Breakdown Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Animated Donut Chart: Valid vs Quarantined */}
        <AnimatedCard hoverEffect={false} className="lg:col-span-5 p-5 bg-white flex flex-col">
          <div className="mb-3">
            <h3 className="text-sm font-bold text-slate-900 tracking-tight flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              Valid vs. Quarantined Split
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Proportion of staged records promoted to Silver vs. quarantined
            </p>
          </div>
          <div className="h-64 w-full relative">
            <AnimatedChartContainer>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={donutData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={60}
                    outerRadius={88}
                    paddingAngle={primary.quarantined_records_count > 0 ? 3 : 0}
                    isAnimationActive={!shouldReduceMotion}
                    animationBegin={120}
                    animationDuration={900}
                    animationEasing="ease-out"
                  >
                    {donutData.map((entry) => (
                      <Cell key={entry.name} fill={entry.fill} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val: any) => [`${Number(val).toLocaleString()} records`, 'Count']}
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E2E8F0',
                      borderRadius: '10px',
                    }}
                  />
                  <Legend verticalAlign="bottom" height={28} iconType="circle" />
                </PieChart>
              </ResponsiveContainer>
            </AnimatedChartContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center pb-7">
              <span className="text-lg font-bold text-slate-900 font-mono">{passRate}%</span>
              <span className="text-[10px] uppercase tracking-wider text-emerald-600 font-semibold">
                Valid
              </span>
            </div>
          </div>
        </AnimatedCard>

        {/* Anomaly Bar Chart OR Green 100% Clean State */}
        <AnimatedCard hoverEffect={false} className="lg:col-span-7 p-5 bg-white flex flex-col justify-between">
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

          {totalAnomalies === 0 ? (
            <div className="flex-1 min-h-[240px] rounded-xl bg-emerald-50/80 border border-emerald-200 flex flex-col items-center justify-center p-6 text-center">
              <div className="w-12 h-12 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center mb-3 shadow-sm">
                <CheckCircle2 className="w-7 h-7" />
              </div>
              <h4 className="text-base font-bold text-emerald-900">
                100% Data Quality — No Issues Detected
              </h4>
              <p className="text-xs text-emerald-700 mt-1 max-w-md">
                All {primary.total_staged_records.toLocaleString()} staged records passed validation with zero missing customer IDs, zero missing descriptions, zero negative quantities, zero zero-price rows, and zero quarantined exceptions.
              </p>
            </div>
          ) : (
            <div className="h-64 w-full">
              <AnimatedChartContainer>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={gatesData} margin={{ top: 10, right: 20, left: 10, bottom: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                    <XAxis dataKey="gate" stroke="#64748B" fontSize={11} tickLine={false} />
                    <YAxis
                      stroke="#94A3B8"
                      fontSize={11}
                      tickLine={false}
                      axisLine={false}
                      allowDecimals={false}
                      tickFormatter={formatCountTick}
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
          )}
        </AnimatedCard>
      </div>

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
            {isLegacyBronze
              ? ' All 5,268 exact duplicate rows from raw Bronze are deterministically preserved using stable source indices.'
              : ' Any exact duplicate rows in uploaded datasets are deterministically preserved using stable source-row fingerprint parity.'}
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
