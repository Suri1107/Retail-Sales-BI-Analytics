import React, { useEffect, useMemo, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import { Users, UserCheck, Search, Repeat } from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import { CustomerRFMMetric } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';

interface CustomerViewsProps {
  viewType: 'customers-directory' | 'customers-cohorts';
  refreshTrigger: number;
}

export const CustomerViews: React.FC<CustomerViewsProps> = ({ viewType, refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const {
    currencySymbol,
    locale,
    countryConfig,
    convertAmount,
    formatCurrency,
    formatCompactCurrency,
  } = useCurrency();
  const shouldReduceMotion = useReducedMotion();

  const [customers, setCustomers] = useState<CustomerRFMMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [repeatOnly, setRepeatOnly] = useState<boolean>(false);

  useEffect(() => {
    if (viewType === 'customers-cohorts') {
      setRepeatOnly(false);
    }
  }, [viewType]);

  const fetchCustomers = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getCustomers(200, viewType === 'customers-directory' ? repeatOnly : false);
      setCustomers(resp.items);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load customers.');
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
  }, [isAuthenticated, refreshTrigger, repeatOnly, viewType]);

  const filtered = useMemo(
    () =>
      customers.filter((c) =>
        c.customer_id ? String(c.customer_id).includes(search.trim()) : 'guest'.includes(search.toLowerCase())
      ),
    [customers, search]
  );

  // Real acquisition-month cohorts from first_purchase_date
  const cohortRows = useMemo(() => {
    const groups = new Map<
      string,
      { cohort: string; totalCustomers: number; repeatCustomers: number; totalOrders: number; netLtv: number }
    >();
    for (const c of filtered) {
      const monthKey = c.first_purchase_date ? c.first_purchase_date.slice(0, 7) : 'Unknown';
      const cur = groups.get(monthKey) || {
        cohort: monthKey,
        totalCustomers: 0,
        repeatCustomers: 0,
        totalOrders: 0,
        netLtv: 0,
      };
      cur.totalCustomers += 1;
      if (c.is_repeat_customer) cur.repeatCustomers += 1;
      cur.totalOrders += c.total_orders;
      cur.netLtv += c.net_monetary_value;
      groups.set(monthKey, cur);
    }
    return Array.from(groups.values())
      .sort((a, b) => a.cohort.localeCompare(b.cohort))
      .map((g) => ({
        ...g,
        retentionPct: g.totalCustomers > 0 ? Number(((g.repeatCustomers / g.totalCustomers) * 100).toFixed(1)) : 0,
        avgLtv: g.totalCustomers > 0 ? g.netLtv / g.totalCustomers : 0,
        avgOrders: g.totalCustomers > 0 ? g.totalOrders / g.totalCustomers : 0,
      }));
  }, [filtered]);

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Customer Directory Authentication Required"
        description="Please log in to inspect customer accounts, cohort retention curves, and monetary spend ranking."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState title="Customer RFM Error" message={error} onRetry={fetchCustomers} />
      </div>
    );
  }

  if (!customers || customers.length === 0) {
    return (
      <div className="p-6">
        <EmptyState title="No Customers Found" description="No customer accounts found." />
      </div>
    );
  }

  const repeatCount = customers.filter((c) => c.is_repeat_customer).length;
  const retentionRate = customers.length > 0 ? (repeatCount / customers.length) * 100 : 0;
  const totalNetLtv = customers.reduce((s, c) => s + c.net_monetary_value, 0);
  const avgLtv = customers.length > 0 ? totalNetLtv / customers.length : 0;

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            {viewType === 'customers-directory' ? (
              <Users className="w-5 h-5 text-[#2855B8]" />
            ) : (
              <Repeat className="w-5 h-5 text-[#25B8BA]" />
            )}
            {viewType === 'customers-directory' ? 'Customer Account Directory' : 'LTV & Cohort Retention'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'customers-directory'
              ? 'Searchable directory of customer accounts, commercial spend, and order history'
              : 'Acquisition-month cohorts, repeat retention rates, and lifetime value distribution'}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search Customer ID..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs focus:outline-none focus:border-[#2855B8]"
            />
          </div>

          {viewType === 'customers-directory' && (
            <button
              onClick={() => setRepeatOnly(!repeatOnly)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border transition-all ${
                repeatOnly
                  ? 'bg-[#2855B8] text-white border-[#2855B8]'
                  : 'bg-white text-slate-700 border-[#E2E8F0] hover:bg-slate-50'
              }`}
            >
              <UserCheck className="w-3.5 h-3.5" />
              <span>Repeat Buyers Only</span>
            </button>
          )}
        </div>
      </div>

      {viewType === 'customers-directory' ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-5 items-stretch">
            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Directory Accounts</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tabular-nums leading-tight">
                <AnimatedCounter value={filtered.length} decimals={0} className="text-slate-900" />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Repeat Buyers</span>
                <span className="font-mono font-semibold text-[#25B8BA] tabular-nums">{repeatCount}</span>
              </div>
            </AnimatedCard>
            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Directory Net Spend</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#2855B8] tabular-nums leading-tight truncate">
                <AnimatedCounter
                  value={convertAmount(totalNetLtv)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-[#2855B8]"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Scope</span>
                <span className="font-mono font-semibold text-slate-700 tabular-nums">Top {customers.length}</span>
              </div>
            </AnimatedCard>
            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Avg Spend / Account</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#7657D6] tabular-nums leading-tight truncate">
                <AnimatedCounter
                  value={convertAmount(avgLtv)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-[#7657D6]"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Retention</span>
                <span className="font-mono font-semibold text-emerald-600">{retentionRate.toFixed(1)}%</span>
              </div>
            </AnimatedCard>
          </div>

          <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Customer Account Records</span>
              <span className="text-xs font-mono text-slate-400">{filtered.length} customers</span>
            </div>
            <div className="overflow-x-auto max-h-[500px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-3 px-4">Customer ID</th>
                    <th className="py-3 px-4 text-center">Status</th>
                    <th className="py-3 px-4">First Purchase</th>
                    <th className="py-3 px-4 text-right">Orders</th>
                    <th className="py-3 px-4 text-right">Units</th>
                    <th className="py-3 px-4 text-right">Gross Spend</th>
                    <th className="py-3 px-4 text-right">Net Value</th>
                    <th className="py-3 px-4 text-right">Return %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {filtered.map((c, idx) => (
                    <tr key={c.customer_id ?? `guest-${idx}`} className="hover:bg-slate-50 transition-colors">
                      <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">
                        {c.customer_id ? `#${c.customer_id}` : 'Guest Checkout'}
                      </td>
                      <td className="py-2.5 px-4 text-center">
                        {c.is_repeat_customer ? (
                          <span className="px-2 py-0.5 rounded-full bg-[#EAF8F8] text-[#25B8BA] font-semibold text-[10px] border border-[#25B8BA]/20">
                            Repeat
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-500 text-[10px]">
                            Single
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-4 font-mono text-slate-500">
                        {c.first_purchase_date ? c.first_purchase_date.slice(0, 10) : '—'}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-700">{c.total_orders}</td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                        {c.total_units_purchased.toLocaleString()}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                        {formatCurrency(c.total_monetary_value)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">
                        {formatCurrency(c.net_monetary_value)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-500">
                        {c.return_rate_pct.toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </AnimatedCard>
        </>
      ) : (
        <>
          {/* Cohort & LTV KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 items-stretch">
            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Acquisition Cohorts</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tabular-nums leading-tight">
                <AnimatedCounter value={cohortRows.length} decimals={0} className="text-slate-900" />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Customers Grouped</span>
                <span className="font-mono font-semibold text-[#2855B8] tabular-nums">{filtered.length}</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Repeat Retention Rate</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-emerald-700 tabular-nums leading-tight">
                <AnimatedCounter value={retentionRate} suffix="%" decimals={1} className="text-emerald-700" />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Repeat Buyers</span>
                <span className="font-mono font-semibold text-emerald-600 tabular-nums">{repeatCount}</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Average Customer LTV</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#2855B8] tabular-nums leading-tight truncate">
                <AnimatedCounter
                  value={convertAmount(avgLtv)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-[#2855B8]"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Net Lifetime Value</span>
                <span className="font-mono font-semibold text-slate-700">Mean</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Aggregate Cohort LTV</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#7657D6] tabular-nums leading-tight truncate">
                <AnimatedCounter
                  value={convertAmount(totalNetLtv)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-[#7657D6]"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Active Cohorts</span>
                <span className="font-mono font-semibold text-[#7657D6]">{cohortRows.length} mos</span>
              </div>
            </AnimatedCard>
          </div>

          {/* Cohort Retention & LTV Chart */}
          <AnimatedCard hoverEffect={false} className="p-5 bg-white">
            <h3 className="text-sm font-bold text-slate-900 mb-1">Cohort Retention % &amp; Average LTV</h3>
            <p className="text-xs text-slate-500 mb-4">
              Repeat-buyer retention percentage and cohort net LTV by first-purchase month
            </p>
            <div className="h-64 w-full">
              <AnimatedChartContainer>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={cohortRows} margin={{ top: 10, right: 20, left: 10, bottom: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                    <XAxis dataKey="cohort" stroke="#64748B" fontSize={11} tickLine={false} />
                    <YAxis yAxisId="left" stroke="#10B981" fontSize={11} tickLine={false} axisLine={false} unit="%" />
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      stroke="#2855B8"
                      fontSize={11}
                      tickLine={false}
                      axisLine={false}
                      tickFormatter={(v) => formatCompactCurrency(Number(v))}
                    />
                    <Tooltip
                      formatter={(val: any, name: any) =>
                        name === 'Retention %' ? [`${val}%`, name] : [formatCurrency(Number(val)), String(name)]
                      }
                      contentStyle={{ backgroundColor: '#fff', border: '1px solid #E2E8F0', borderRadius: '10px' }}
                    />
                    <Legend />
                    <Bar yAxisId="left" dataKey="retentionPct" name="Retention %" fill="#10B981" radius={[4, 4, 0, 0]} isAnimationActive={!shouldReduceMotion} />
                    <Bar yAxisId="right" dataKey="avgLtv" name="Avg Cohort LTV" fill="#2855B8" radius={[4, 4, 0, 0]} isAnimationActive={!shouldReduceMotion} />
                  </BarChart>
                </ResponsiveContainer>
              </AnimatedChartContainer>
            </div>
          </AnimatedCard>

          {/* Cohort Breakdown Table */}
          <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Acquisition Cohort Retention &amp; LTV Table</span>
              <span className="text-xs font-mono text-slate-400">{cohortRows.length} cohorts</span>
            </div>
            <div className="overflow-x-auto max-h-[460px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-3 px-4">Cohort Month</th>
                    <th className="py-3 px-4 text-right">Customers</th>
                    <th className="py-3 px-4 text-right">Repeat Buyers</th>
                    <th className="py-3 px-4 text-right">Retention %</th>
                    <th className="py-3 px-4 text-right">Avg Orders</th>
                    <th className="py-3 px-4 text-right">Avg LTV</th>
                    <th className="py-3 px-4 text-right">Cohort Net LTV</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {cohortRows.map((g) => (
                    <tr key={g.cohort} className="hover:bg-slate-50 transition-colors">
                      <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{g.cohort}</td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-700">{g.totalCustomers}</td>
                      <td className="py-2.5 px-4 text-right font-mono text-emerald-700 font-semibold">{g.repeatCustomers}</td>
                      <td className="py-2.5 px-4 text-right font-mono text-emerald-600 font-bold">{g.retentionPct}%</td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">{g.avgOrders.toFixed(1)}</td>
                      <td className="py-2.5 px-4 text-right font-mono text-[#7657D6] font-semibold">
                        {formatCurrency(g.avgLtv)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">
                        {formatCurrency(g.netLtv)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </AnimatedCard>
        </>
      )}
    </AnimatedPage>
  );
};
