import React, { useEffect, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import {
  Users,
  UserCheck,
  UserX,
  CreditCard,
} from 'lucide-react';
import { CustomerRFMMetric } from '../../types';
import { apiService } from '../../services/api';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';

interface CustomersTabProps {
  refreshTrigger: number;
}

export const CustomersTab: React.FC<CustomersTabProps> = ({ refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const { currencySymbol, locale, countryConfig, convertAmount, formatCurrency } = useCurrency();
  const shouldReduceMotion = useReducedMotion();
  const [customers, setCustomers] = useState<CustomerRFMMetric[]>([]);
  const [repeatOnly, setRepeatOnly] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCustomers = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getCustomers(100, repeatOnly);
      setCustomers(resp.items);
    } catch (err: any) {
      setError(
        err.response?.data?.detail ||
          err.message ||
          'Failed to load customer RFM analytics.'
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchCustomers();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger, repeatOnly]);

  if (authLoading || (isAuthenticated && loading)) {
    return <LoadingSkeleton rows={6} className="p-6" />;
  }

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Customer RFM Authentication Required"
        description="Please log in to analyze customer lifetime value (LTV), repeat buyer conversion, and recency distribution."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState
          title="Customer RFM Analytics Error"
          message={error}
          onRetry={fetchCustomers}
        />
      </div>
    );
  }

  if (!customers || customers.length === 0) {
    return (
      <div className="p-6">
        <EmptyState
          title="No Customer Profiles Found"
          description="There are no registered customer records in the active dataset."
        />
      </div>
    );
  }

  const totalLoaded = customers.length;
  const repeatCount = customers.filter((c) => c.is_repeat_customer).length;
  const singleOrderCount = totalLoaded - repeatCount;
  const repeatRatioPct = totalLoaded > 0 ? (repeatCount / totalLoaded) * 100 : 0;
  const totalCustomerSpend = customers.reduce((acc, c) => acc + c.net_monetary_value, 0);

  const pieData = [
    { name: 'Repeat Buyers (≥2 orders)', value: repeatCount, color: '#2855B8' },
    { name: 'Single-Order Buyers', value: singleOrderCount, color: '#25B8BA' },
  ];

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      {/* Header & Filter Toggle */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <Users className="w-5 h-5 text-[#2855B8]" />
            Customer RFM Segmentation & Cohort Value
            <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-[#2855B8] border border-blue-100">
              RFM Analytics
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Analyze customer lifetime value (LTV), repeat buyer conversion, and recency distribution
          </p>
        </div>

        {/* Repeat Filter Toggle */}
        <div className="flex items-center gap-1 p-1 rounded-lg bg-white border border-[#E2E8F0] shadow-sm">
          <button
            onClick={() => setRepeatOnly(false)}
            className={`px-3 py-1.5 rounded-md text-xs font-semibold transition-all ${
              !repeatOnly
                ? 'bg-[#152747] text-white shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            All Registered Buyers
          </button>
          <button
            onClick={() => setRepeatOnly(true)}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition-all ${
              repeatOnly
                ? 'bg-[#152747] text-white shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <UserCheck className="w-3.5 h-3.5" />
            Repeat Buyers Only
          </button>
        </div>
      </div>

      {/* Top Level RFM Metric Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5 items-stretch">
        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <div className="flex items-start justify-between gap-2 min-w-0">
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
                Repeat Buyer Ratio
              </p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tracking-tight tabular-nums leading-tight flex items-baseline gap-1">
                <AnimatedCounter
                  value={repeatRatioPct}
                  suffix="%"
                  decimals={1}
                  className="text-[#2855B8]"
                />
              </div>
            </div>
            <div className="w-10 h-10 rounded-xl bg-blue-50 border border-blue-100 flex items-center justify-center text-[#2855B8] shrink-0">
              <UserCheck className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Repeat Customers</span>
            <span className="font-mono text-slate-900 font-semibold tabular-nums">{repeatCount} buyers</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <div className="flex items-start justify-between gap-2 min-w-0">
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
                Total Cohort Net Spend
              </p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tracking-tight tabular-nums leading-tight truncate">
                <AnimatedCounter
                  value={convertAmount(totalCustomerSpend)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-slate-900"
                />
              </div>
            </div>
            <div className="w-10 h-10 rounded-xl bg-violet-50 border border-violet-100 flex items-center justify-center text-[#7657D6] shrink-0">
              <CreditCard className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Customer Base</span>
            <span className="font-mono text-[#7657D6] font-semibold tabular-nums">{totalLoaded} profiles</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Single-Order Conversion
              </p>
              <div className="mt-2 text-2xl font-bold text-slate-900 tracking-tight">
                <AnimatedCounter
                  value={totalLoaded > 0 ? (singleOrderCount / totalLoaded) * 100 : 0}
                  suffix="%"
                  decimals={1}
                  className="text-slate-900"
                />
              </div>
            </div>
            <div className="w-10 h-10 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-center text-slate-600">
              <UserX className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between text-xs">
            <span className="text-slate-500">First-Time Only</span>
            <span className="font-mono text-slate-700 font-semibold">{singleOrderCount} accounts</span>
          </div>
        </AnimatedCard>
      </div>

      {/* Donut Chart & Cohort Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <AnimatedCard hoverEffect={false} className="p-5 bg-white flex flex-col items-center justify-center">
          <h3 className="text-sm font-bold text-slate-900 mb-1 self-start">
            Buyer Retention Ratio
          </h3>
          <p className="text-xs text-slate-500 mb-4 self-start">
            Distribution of one-time vs repeat commercial purchasers
          </p>

          <div className="w-full h-56 flex items-center justify-center">
            <AnimatedChartContainer chartKey={repeatOnly ? 'repeat' : 'all'}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={60}
                    outerRadius={85}
                    paddingAngle={4}
                    dataKey="value"
                    isAnimationActive={!shouldReduceMotion}
                    animationBegin={140}
                    animationDuration={1000}
                    animationEasing="ease-out"
                  >
                    {pieData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color} stroke="#FFFFFF" strokeWidth={2} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val: any) => [`${val} customers`, 'Count']}
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E2E8F0',
                      borderRadius: '10px',
                    }}
                  />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </AnimatedChartContainer>
          </div>
        </AnimatedCard>

        {/* Customer RFM Ranking Table */}
        <AnimatedCard hoverEffect={false} className="p-0 bg-white lg:col-span-2 overflow-hidden flex flex-col">
          <div className="p-4 border-b border-[#E2E8F0] flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Users className="w-4 h-4 text-[#2855B8]" />
                Top Customer Spenders (LTV)
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Highest lifetime value customers in the active tenant dataset
              </p>
            </div>
            <span className="text-xs font-mono font-medium text-slate-500">{customers.length} analyzed</span>
          </div>

          <div className="overflow-x-auto max-h-80">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-slate-600 border-b border-[#E2E8F0] font-semibold text-[11px] uppercase tracking-wider sticky top-0">
                <tr>
                  <th className="py-2.5 px-4">Customer ID</th>
                  <th className="py-2.5 px-4 text-center">Cohort</th>
                  <th className="py-2.5 px-4 text-right">Orders</th>
                  <th className="py-2.5 px-4 text-right">Units</th>
                  <th className="py-2.5 px-4 text-right">Gross Spend</th>
                  <th className="py-2.5 px-4 text-right">Refunds</th>
                  <th className="py-2.5 px-4 text-right">Net Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {customers.slice(0, 25).map((c) => (
                  <tr key={c.customer_id || Math.random()} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">
                      {c.customer_id ? `#${c.customer_id}` : 'Guest Checkout'}
                    </td>
                    <td className="py-2.5 px-4 text-center">
                      {c.is_repeat_customer ? (
                        <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                          Repeat
                        </span>
                      ) : (
                        <span className="inline-flex items-center text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
                          Single
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono text-slate-700 font-medium">
                      {c.total_orders}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                      {c.total_units_purchased.toLocaleString()}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                      {formatCurrency(c.total_monetary_value)}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono text-rose-600">
                      {c.total_refunds > 0 ? `-${formatCurrency(c.total_refunds)}` : formatCurrency(0)}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">
                      {formatCurrency(c.net_monetary_value)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </AnimatedCard>
      </div>
    </AnimatedPage>
  );
};
