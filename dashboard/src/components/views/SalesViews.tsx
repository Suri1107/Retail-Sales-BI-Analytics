import React, { useEffect, useMemo, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import {
  ShoppingCart,
  DollarSign,
  Calendar,
  Search,
  CheckCircle2,
  TrendingUp,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  Legend,
} from 'recharts';
import { DailySalesMetric, MonthlySalesMetric, SalesOverview } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';

interface SalesViewsProps {
  viewType: 'sales-orders' | 'sales-revenue';
  refreshTrigger: number;
}

export const SalesViews: React.FC<SalesViewsProps> = ({ viewType, refreshTrigger }) => {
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

  const [dailyData, setDailyData] = useState<DailySalesMetric[]>([]);
  const [monthlyData, setMonthlyData] = useState<MonthlySalesMetric[]>([]);
  const [overview, setOverview] = useState<SalesOverview | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState('');

  const fetchSalesData = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const [dailyResp, ovResp, monthlyResp] = await Promise.all([
        apiService.getDailyTrends(undefined, undefined, 90),
        apiService.getOverview(),
        apiService.getMonthlyTrends(),
      ]);
      setDailyData(dailyResp.items);
      setOverview(ovResp);
      setMonthlyData(monthlyResp.items);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load sales data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchSalesData();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger]);

  const filtered = useMemo(
    () => dailyData.filter((d) => d.sales_date.includes(searchTerm.trim())),
    [dailyData, searchTerm]
  );

  // Gross-to-Net Waterfall bars for Revenue Reconciliation
  const waterfallData = useMemo(() => {
    if (!overview) return [];
    const gross = overview.gross_sales;
    const refunds = overview.credit_note_refunds;
    const net = overview.net_sales;
    const baseAfterRefund = Math.max(0, gross - refunds);
    return [
      {
        stage: 'Gross Billing',
        base: 0,
        value: gross,
        raw: gross,
        fill: '#2855B8',
      },
      {
        stage: 'Credit Deductions',
        base: baseAfterRefund,
        value: refunds,
        raw: -refunds,
        fill: '#EF4444',
      },
      {
        stage: 'Net Commercial',
        base: 0,
        value: net,
        raw: net,
        fill: '#10B981',
      },
    ];
  }, [overview]);

  if (authLoading || (isAuthenticated && loading)) {
    return <LoadingSkeleton rows={6} className="p-6" />;
  }

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Commercial Sales Authentication Required"
        description="Please log in to inspect orders, fulfillment records, and revenue reconciliation ledger."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState title="Sales Analytics Error" message={error} onRetry={fetchSalesData} />
      </div>
    );
  }

  if (!dailyData || dailyData.length === 0) {
    return (
      <div className="p-6">
        <EmptyState title="No Sales Transactions" description="No daily sales logs found." />
      </div>
    );
  }

  const totalOrders = overview?.total_orders ?? dailyData.reduce((s, d) => s + d.total_invoices, 0);
  const totalUnits = overview?.total_units_sold ?? dailyData.reduce((s, d) => s + d.total_units_sold, 0);
  const avgOrderVal = overview?.average_order_value ?? 0;
  const guestOrders = overview?.guest_orders ?? 0;
  const guestSharePct = totalOrders > 0 ? (guestOrders / totalOrders) * 100 : 0;

  const grossSales = overview?.gross_sales ?? dailyData.reduce((s, d) => s + d.gross_commercial_revenue, 0);
  const totalRefunds = overview?.credit_note_refunds ?? dailyData.reduce((s, d) => s + d.credit_note_refunds, 0);
  const netSales = overview?.net_sales ?? dailyData.reduce((s, d) => s + d.net_commercial_revenue, 0);
  const returnRatePct = overview?.return_rate_pct ?? (grossSales > 0 ? (totalRefunds / grossSales) * 100 : 0);
  const globalVariance = netSales - (grossSales - totalRefunds);

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            {viewType === 'sales-orders' ? (
              <ShoppingCart className="w-5 h-5 text-[#2855B8]" />
            ) : (
              <DollarSign className="w-5 h-5 text-[#25B8BA]" />
            )}
            {viewType === 'sales-orders' ? 'Commercial Orders & Fulfillment' : 'Revenue Reconciliation'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'sales-orders'
              ? 'Order KPIs, daily invoice volume, units per order, AOV, and searchable order ledger'
              : 'Gross-to-net financial waterfall, credit note deductions, monthly trends, and variance audit'}
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Filter by date (YYYY-MM-DD)..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs focus:outline-none focus:border-[#2855B8]"
            />
          </div>
        </div>
      </div>

      {viewType === 'sales-orders' ? (
        <>
          {/* Orders KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            <AnimatedCard className="p-5 bg-white">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Total Commercial Orders
              </p>
              <div className="mt-2 text-2xl font-bold text-slate-900 tracking-tight">
                <AnimatedCounter value={totalOrders} decimals={0} className="text-slate-900" />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Active Days</span>
                <span className="font-mono font-semibold text-[#2855B8]">{dailyData.length} days</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Total Units Fulfilled
              </p>
              <div className="mt-2 text-2xl font-bold text-[#2855B8] tracking-tight">
                <AnimatedCounter value={totalUnits} decimals={0} className="text-[#2855B8]" />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Avg Units / Order</span>
                <span className="font-mono font-semibold text-slate-800">
                  {totalOrders > 0 ? (totalUnits / totalOrders).toFixed(1) : '0.0'}
                </span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Average Order Value (AOV)
              </p>
              <div className="mt-2 text-2xl font-bold text-emerald-700 tracking-tight">
                <AnimatedCounter
                  value={convertAmount(avgOrderVal)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-emerald-700"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Net per Invoice</span>
                <span className="font-mono font-semibold text-emerald-600">Commercial</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Guest Checkout Orders
              </p>
              <div className="mt-2 text-2xl font-bold text-[#7657D6] tracking-tight">
                <AnimatedCounter value={guestOrders} decimals={0} className="text-[#7657D6]" />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Guest Share</span>
                <span className="font-mono font-semibold text-[#7657D6]">{guestSharePct.toFixed(1)}%</span>
              </div>
            </AnimatedCard>
          </div>

          {/* Order Volume Trend Chart */}
          <AnimatedCard hoverEffect={false} className="p-5 bg-white">
            <div className="mb-4">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <TrendingUp className="w-4 h-4 text-[#2855B8]" />
                Daily Order Volume &amp; Average Order Value
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Invoice throughput alongside daily order value across active dates
              </p>
            </div>
            <div className="h-64 w-full">
              <AnimatedChartContainer>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={filtered} margin={{ top: 10, right: 20, left: 10, bottom: 10 }}>
                    <defs>
                      <linearGradient id="ordersGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2855B8" stopOpacity={0.28} />
                        <stop offset="95%" stopColor="#2855B8" stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                    <XAxis dataKey="sales_date" stroke="#64748B" fontSize={11} tickLine={false} minTickGap={24} />
                    <YAxis stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} />
                    <Tooltip
                      formatter={(val: any, name: any) =>
                        name === 'Invoices' ? [Number(val).toLocaleString(), 'Invoices'] : [Number(val).toLocaleString(), name]
                      }
                      contentStyle={{ backgroundColor: '#fff', border: '1px solid #E2E8F0', borderRadius: '10px' }}
                    />
                    <Legend />
                    <Area
                      type="monotone"
                      dataKey="total_invoices"
                      name="Invoices"
                      stroke="#2855B8"
                      strokeWidth={2}
                      fill="url(#ordersGrad)"
                      isAnimationActive={!shouldReduceMotion}
                      animationDuration={900}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </AnimatedChartContainer>
            </div>
          </AnimatedCard>

          {/* Invoice-Level Daily Ledger */}
          <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Order &amp; Fulfillment Activity Ledger</span>
              <span className="text-xs font-mono text-slate-400">{filtered.length} dates recorded</span>
            </div>
            <div className="overflow-x-auto max-h-[460px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-3 px-4">Order Date</th>
                    <th className="py-3 px-4 text-right">Invoices</th>
                    <th className="py-3 px-4 text-right">Unique Customers</th>
                    <th className="py-3 px-4 text-right">Units Fulfilled</th>
                    <th className="py-3 px-4 text-right">Units / Order</th>
                    <th className="py-3 px-4 text-right">AOV</th>
                    <th className="py-3 px-4 text-right">Net Order Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {filtered.map((row) => (
                    <tr key={row.sales_date} className="hover:bg-slate-50 transition-colors">
                      <td className="py-2.5 px-4 font-mono font-medium text-slate-700 flex items-center gap-1.5">
                        <Calendar className="w-3.5 h-3.5 text-slate-400" />
                        {row.sales_date}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono font-semibold text-[#2855B8]">
                        {row.total_invoices.toLocaleString()}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                        {row.total_customers.toLocaleString()}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-700">
                        {row.total_units_sold.toLocaleString()}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                        {row.total_invoices > 0 ? (row.total_units_sold / row.total_invoices).toFixed(1) : '0.0'}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-[#7657D6] font-semibold">
                        {formatCurrency(row.average_order_value)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">
                        {formatCurrency(row.net_commercial_revenue)}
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
          {/* Revenue Reconciliation KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 items-stretch">
            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
                  Gross Commercial Billing
                </p>
                <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#2855B8] tracking-tight tabular-nums leading-tight truncate">
                  <AnimatedCounter
                    value={convertAmount(grossSales)}
                    prefix={currencySymbol}
                    decimals={countryConfig.zeroDecimal ? 0 : 2}
                    locale={locale}
                    className="text-[#2855B8] whitespace-nowrap"
                  />
                </div>
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500 truncate">Pre-Deduction</span>
                <span className="font-mono font-semibold text-slate-700 shrink-0">100.0%</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
                  Credit Note Deductions
                </p>
                <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-rose-600 tracking-tight tabular-nums leading-tight truncate">
                  <AnimatedCounter
                    value={convertAmount(totalRefunds)}
                    prefix={`-${currencySymbol}`}
                    decimals={countryConfig.zeroDecimal ? 0 : 2}
                    locale={locale}
                    className="text-rose-600 whitespace-nowrap"
                  />
                </div>
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500 truncate">Return / Deduction Rate</span>
                <span className="font-mono font-semibold text-rose-600 shrink-0">{returnRatePct.toFixed(2)}%</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
                  Net Commercial Revenue
                </p>
                <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-emerald-700 tracking-tight tabular-nums leading-tight truncate">
                  <AnimatedCounter
                    value={convertAmount(netSales)}
                    prefix={currencySymbol}
                    decimals={countryConfig.zeroDecimal ? 0 : 2}
                    locale={locale}
                    className="text-emerald-700 whitespace-nowrap"
                  />
                </div>
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500 truncate">Realization</span>
                <span className="font-mono font-semibold text-emerald-600 shrink-0">
                  {grossSales > 0 ? ((netSales / grossSales) * 100).toFixed(2) : '0.00'}%
                </span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
                  Reconciliation Variance
                </p>
                <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tracking-tight tabular-nums leading-tight flex items-center gap-2 min-w-0">
                  <span className="truncate whitespace-nowrap">{formatCurrency(globalVariance)}</span>
                  {Math.abs(globalVariance) < 0.01 && <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />}
                </div>
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500 truncate">Status</span>
                <span className="font-mono font-semibold text-emerald-600 shrink-0">
                  {Math.abs(globalVariance) < 0.01 ? 'BALANCED' : 'VARIANCE'}
                </span>
              </div>
            </AnimatedCard>
          </div>

          {/* Waterfall + Monthly Gross-to-Net Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <AnimatedCard hoverEffect={false} className="lg:col-span-5 p-5 bg-white">
              <h3 className="text-sm font-bold text-slate-900 mb-1">Gross-to-Net Revenue Waterfall</h3>
              <p className="text-xs text-slate-500 mb-4">
                Bridge from gross commercial invoices to net realized turnover
              </p>
              <div className="h-64 w-full">
                <AnimatedChartContainer>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={waterfallData} margin={{ top: 10, right: 10, left: 10, bottom: 10 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                      <XAxis dataKey="stage" stroke="#64748B" fontSize={11} tickLine={false} />
                      <YAxis
                        stroke="#94A3B8"
                        fontSize={11}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(val) => formatCompactCurrency(Number(val))}
                      />
                      <Tooltip
                        formatter={(_val: any, _name: any, item: any) => [
                          formatCurrency(Number(item?.payload?.raw ?? 0)),
                          item?.payload?.stage || 'Amount',
                        ]}
                        contentStyle={{ backgroundColor: '#fff', border: '1px solid #E2E8F0', borderRadius: '10px' }}
                      />
                      <Bar dataKey="base" stackId="wf" fill="transparent" isAnimationActive={false} />
                      <Bar
                        dataKey="value"
                        stackId="wf"
                        radius={[5, 5, 0, 0]}
                        isAnimationActive={!shouldReduceMotion}
                        animationDuration={850}
                      >
                        {waterfallData.map((entry) => (
                          <Cell key={entry.stage} fill={entry.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </AnimatedChartContainer>
              </div>
            </AnimatedCard>

            <AnimatedCard hoverEffect={false} className="lg:col-span-7 p-5 bg-white">
              <h3 className="text-sm font-bold text-slate-900 mb-1">Monthly Gross vs. Net Revenue &amp; Deductions</h3>
              <p className="text-xs text-slate-500 mb-4">
                Period-over-period gross billing, refund deductions, and net commercial revenue
              </p>
              <div className="h-64 w-full">
                <AnimatedChartContainer>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={monthlyData} margin={{ top: 10, right: 10, left: 10, bottom: 10 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                      <XAxis dataKey="year_month_label" stroke="#64748B" fontSize={11} tickLine={false} />
                      <YAxis
                        stroke="#94A3B8"
                        fontSize={11}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(val) => formatCompactCurrency(Number(val))}
                      />
                      <Tooltip
                        formatter={(val: any, name: any) => [formatCurrency(Number(val)), String(name)]}
                        contentStyle={{ backgroundColor: '#fff', border: '1px solid #E2E8F0', borderRadius: '10px' }}
                      />
                      <Legend />
                      <Bar dataKey="gross_commercial_revenue" name="Gross Billing" fill="#2855B8" radius={[3, 3, 0, 0]} isAnimationActive={!shouldReduceMotion} />
                      <Bar dataKey="credit_note_refunds" name="Refunds" fill="#EF4444" radius={[3, 3, 0, 0]} isAnimationActive={!shouldReduceMotion} />
                      <Bar dataKey="net_commercial_revenue" name="Net Revenue" fill="#10B981" radius={[3, 3, 0, 0]} isAnimationActive={!shouldReduceMotion} />
                    </BarChart>
                  </ResponsiveContainer>
                </AnimatedChartContainer>
              </div>
            </AnimatedCard>
          </div>

          {/* Daily Financial Reconciliation Table */}
          <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Daily Gross-to-Net Reconciliation Table</span>
              <span className="text-xs font-mono text-slate-400">{filtered.length} dates audited</span>
            </div>
            <div className="overflow-x-auto max-h-[460px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-3 px-4">Period Date</th>
                    <th className="py-3 px-4 text-right">Gross Billing</th>
                    <th className="py-3 px-4 text-right">Credit Deductions</th>
                    <th className="py-3 px-4 text-right">Expected Net</th>
                    <th className="py-3 px-4 text-right">Reported Net</th>
                    <th className="py-3 px-4 text-right">Variance</th>
                    <th className="py-3 px-4 text-right">Deduction %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {filtered.map((row) => {
                    const expectedNet = row.gross_commercial_revenue - row.credit_note_refunds;
                    const diff = row.net_commercial_revenue - expectedNet;
                    const dedPct =
                      row.gross_commercial_revenue > 0
                        ? (row.credit_note_refunds / row.gross_commercial_revenue) * 100
                        : 0;
                    return (
                      <tr key={row.sales_date} className="hover:bg-slate-50 transition-colors">
                        <td className="py-2.5 px-4 font-mono font-medium text-slate-700 flex items-center gap-1.5">
                          <Calendar className="w-3.5 h-3.5 text-slate-400" />
                          {row.sales_date}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono text-slate-700">
                          {formatCurrency(row.gross_commercial_revenue)}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono text-rose-600">
                          {row.credit_note_refunds > 0 ? `-${formatCurrency(row.credit_note_refunds)}` : formatCurrency(0)}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                          {formatCurrency(expectedNet)}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono font-bold text-emerald-700">
                          {formatCurrency(row.net_commercial_revenue)}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                          {formatCurrency(diff)}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                          {dedPct.toFixed(1)}%
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </AnimatedCard>
        </>
      )}
    </AnimatedPage>
  );
};
