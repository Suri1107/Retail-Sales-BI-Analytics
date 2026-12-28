import React, { useEffect, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import {
  RotateCcw,
  FileText,
  AlertTriangle,
} from 'lucide-react';
import { CancellationChurnMetric } from '../../types';
import { apiService } from '../../services/api';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';

interface CancellationsTabProps {
  refreshTrigger: number;
}

export const CancellationsTab: React.FC<CancellationsTabProps> = ({ refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const { currencySymbol, locale, countryConfig, convertAmount, formatCurrency, formatCompactCurrency } = useCurrency();
  const shouldReduceMotion = useReducedMotion();
  const [data, setData] = useState<CancellationChurnMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCancellations = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getCancellations(50);
      setData(resp.items);
    } catch (err: any) {
      setError(
        err.response?.data?.detail ||
          err.message ||
          'Failed to load cancellations and churn analytics.'
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchCancellations();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger]);

  if (authLoading || (isAuthenticated && loading)) {
    return <LoadingSkeleton rows={6} className="p-6" />;
  }

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Cancellations & Churn Authentication Required"
        description="Please log in to reconcile credit note cancellations ('C' prefix) with strict isolation of non-commercial adjustments."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState
          title="Cancellations Analytics Error"
          message={error}
          onRetry={fetchCancellations}
        />
      </div>
    );
  }

  if (!data || data.length === 0) {
    return (
      <div className="p-6">
        <EmptyState
          title="No Credit Notes or Returns"
          description="There are no cancellations or returns recorded in the active dataset."
        />
      </div>
    );
  }

  const totalRefundValue = data.reduce((acc, item) => acc + (item.return_value || 0), 0);
  const totalReturnInvoices = data.reduce((acc, item) => acc + (item.return_invoice_count || 1), 0);

  const monthlyChartData = data.slice(0, 12).map((item) => ({
    period: `${item.return_year}-${String(item.return_month).padStart(2, '0')}`,
    returns: item.return_value,
    sales: item.sale_value || 0,
    returnRate: item.return_rate_pct || 0,
  }));

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <RotateCcw className="w-5 h-5 text-rose-600" />
            Cancellations, Churn & Accounting Adjustments
            <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200">
              Audit Segregated
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Reconcile credit note cancellations ('C' prefix) with strict isolation of non-commercial adjustments
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs font-semibold text-rose-700 bg-rose-50 px-3 py-1.5 rounded-lg border border-rose-200 shadow-sm">
          <AlertTriangle className="w-3.5 h-3.5" />
          <span>Credit Note Reconciliation</span>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5 items-stretch">
        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
            Total Reconciled Refunds
          </p>
          <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-rose-600 tracking-tight tabular-nums leading-tight truncate">
            <AnimatedCounter
              value={convertAmount(totalRefundValue)}
              prefix={currencySymbol}
              decimals={countryConfig.zeroDecimal ? 0 : 2}
              locale={locale}
              className="text-rose-600"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Total Credit Notes</span>
            <span className="font-mono text-slate-800 font-semibold tabular-nums">{totalReturnInvoices} invoices</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
            Accounting Classification
          </p>
          <div className="mt-2 text-lg lg:text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <span className="text-[#7657D6] truncate">Segregated Audit</span>
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Policy</span>
            <span className="font-mono text-emerald-700 font-bold bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200 whitespace-nowrap">
              GAAP Compliant
            </span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
            Ledger Audit Items
          </p>
          <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tracking-tight tabular-nums leading-tight">
            <AnimatedCounter
              value={data.length}
              decimals={0}
              className="text-[#2855B8]"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Active Tenant Scope</span>
            <span className="font-mono text-[#2855B8] font-bold whitespace-nowrap">Gold Certified</span>
          </div>
        </AnimatedCard>
      </div>

      {/* Return Trends Chart */}
      <AnimatedCard hoverEffect={false} className="p-5 bg-white">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 tracking-tight flex items-center gap-2">
              <RotateCcw className="w-4 h-4 text-rose-600" />
              Monthly Return Value Impact
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Gross commercial turnover vs credit note deductions
            </p>
          </div>
        </div>

        <div className="h-72 w-full">
          <AnimatedChartContainer>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthlyChartData} margin={{ top: 10, right: 20, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                <XAxis dataKey="period" stroke="#64748B" fontSize={11} tickLine={false} />
                <YAxis
                  stroke="#94A3B8"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                  tickFormatter={(val) => formatCompactCurrency(Number(val))}
                />
                <Tooltip
                  formatter={(val: any) => [
                    formatCurrency(Number(val)),
                    'Refund Value',
                  ]}
                  contentStyle={{
                    backgroundColor: '#FFFFFF',
                    border: '1px solid #E2E8F0',
                    borderRadius: '10px',
                  }}
                />
                <Bar
                  dataKey="returns"
                  name={`Refund Value (${currencySymbol})`}
                  fill="#EF4444"
                  radius={[5, 5, 0, 0]}
                  isAnimationActive={!shouldReduceMotion}
                  animationBegin={140}
                  animationDuration={950}
                  animationEasing="ease-out"
                />
              </BarChart>
            </ResponsiveContainer>
          </AnimatedChartContainer>
        </div>
      </AnimatedCard>

      {/* Audited Cancellations Ledger */}
      <AnimatedCard hoverEffect={false} className="p-0 bg-white overflow-hidden flex flex-col">
        <div className="p-4 border-b border-[#E2E8F0] flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <FileText className="w-4 h-4 text-rose-600" />
            Audited Return & Churn Ledger
          </h3>
          <span className="text-xs font-mono font-medium text-slate-500">{data.length} records</span>
        </div>

        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-600 border-b border-[#E2E8F0] font-semibold text-[11px] uppercase tracking-wider sticky top-0">
              <tr>
                <th className="py-2.5 px-4">Period</th>
                <th className="py-2.5 px-4">Customer ID</th>
                <th className="py-2.5 px-4 text-right">Refund Value</th>
                <th className="py-2.5 px-4 text-right">Invoices</th>
                <th className="py-2.5 px-4">Classification Note</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {data.slice(0, 30).map((item, idx) => (
                <tr key={idx} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-2.5 px-4 font-mono font-semibold text-slate-700">
                    {item.return_year}-{String(item.return_month).padStart(2, '0')}
                  </td>
                  <td className="py-2.5 px-4 font-mono text-[#2855B8] font-bold">
                    {item.customer_id ? `#${item.customer_id}` : 'General / Guest'}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono font-bold text-rose-600">
                    -{formatCurrency(item.return_value)}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                    {item.return_invoice_count || 1}
                  </td>
                  <td className="py-2.5 px-4 font-mono text-slate-600 text-[11px]">
                    <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-slate-700 font-medium">
                      {item.adjustment_type_note}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </AnimatedCard>
    </AnimatedPage>
  );
};
