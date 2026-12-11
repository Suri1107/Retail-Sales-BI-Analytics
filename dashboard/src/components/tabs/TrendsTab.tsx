import React, { useEffect, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import {
  Calendar,
  Activity,
} from 'lucide-react';
import { DailySalesMetric, MonthlySalesMetric } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';

interface TrendsTabProps {
  refreshTrigger: number;
}

export const TrendsTab: React.FC<TrendsTabProps> = ({ refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const { currencySymbol, formatCurrency, formatCompactCurrency } = useCurrency();
  const shouldReduceMotion = useReducedMotion();
  const [viewMode, setViewMode] = useState<'monthly' | 'daily'>('monthly');
  const [dailyData, setDailyData] = useState<DailySalesMetric[]>([]);
  const [monthlyData, setMonthlyData] = useState<MonthlySalesMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchTrends = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const [monthlyResp, dailyResp] = await Promise.all([
        apiService.getMonthlyTrends(36),
        apiService.getDailyTrends(undefined, undefined, 45),
      ]);
      setMonthlyData(monthlyResp.items);
      setDailyData(dailyResp.items);
    } catch (err: any) {
      setError(
        err.response?.data?.detail ||
          err.message ||
          'Failed to load sales trend analytics.'
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchTrends();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger]);

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Sales Trends Authentication Required"
        description="Please log in to view commercial revenue trajectories, gross billing progression, and temporal invoice velocity."
      />
    );
  }

  if (error) return <div className="p-6"><ErrorState title="Sales Trends Error" message={error} onRetry={fetchTrends} /></div>;

  const activeSeries = viewMode === 'monthly' ? monthlyData : dailyData;
  if (!activeSeries || activeSeries.length === 0) {
    return <div className="p-6"><EmptyState title="No Trend Data" description="No time-series data found." /></div>;
  }

  const chartData = activeSeries.map((item: any) => ({
    label: item.year_month_label || item.sales_date,
    netRevenue: item.net_commercial_revenue,
    grossRevenue: item.gross_commercial_revenue,
    refunds: item.credit_note_refunds,
    orders: item.total_invoices,
    units: item.total_units_sold,
    aov: item.average_order_value,
  }));

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">Sales Trends & Trajectory</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Temporal turnover, volume progression, and order value trends across time
          </p>
        </div>

        <div className="flex items-center p-1 rounded-lg bg-white border border-[#E2E8F0] shadow-sm">
          <button
            onClick={() => setViewMode('monthly')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition-all ${
              viewMode === 'monthly' ? 'bg-[#152747] text-white shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Calendar className="w-3.5 h-3.5" />
            Monthly Aggregates
          </button>
          <button
            onClick={() => setViewMode('daily')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition-all ${
              viewMode === 'daily' ? 'bg-[#152747] text-white shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Activity className="w-3.5 h-3.5" />
            Daily Trajectory (45d)
          </button>
        </div>
      </div>

      {/* Main Revenue Area Chart */}
      <AnimatedCard hoverEffect={false} className="p-5 bg-white">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-bold text-slate-900">Commercial Revenue Trajectory</h3>
          <div className="flex items-center gap-4 text-xs font-semibold text-slate-600">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#2855B8]" />
              Net Revenue
            </span>
            <span className="flex items-center gap-1.5 text-slate-400">
              <span className="w-2.5 h-2.5 rounded-full bg-[#7657D6]" />
              Gross Billing
            </span>
          </div>
        </div>

        <div className="h-72 w-full">
          <AnimatedChartContainer chartKey={`rev-${viewMode}`}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 10, right: 10, left: 10, bottom: 10 }}>
                <defs>
                  <linearGradient id="netRevGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2855B8" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#2855B8" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                <XAxis dataKey="label" stroke="#94A3B8" fontSize={11} tickLine={false} />
                <YAxis
                  stroke="#94A3B8"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                  tickFormatter={(val) => formatCompactCurrency(Number(val))}
                />
                <Tooltip
                  formatter={(val: any, name: string) => [
                    formatCurrency(Number(val)),
                    name === 'netRevenue' ? 'Net Revenue' : 'Gross Sales',
                  ]}
                  contentStyle={{
                    backgroundColor: '#FFFFFF',
                    border: '1px solid #E2E8F0',
                    borderRadius: '10px',
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="grossRevenue"
                  stroke="#7657D6"
                  strokeWidth={1.75}
                  fillOpacity={0}
                  isAnimationActive={!shouldReduceMotion}
                  animationBegin={0}
                  animationDuration={1000}
                  animationEasing="ease-out"
                />
                <Area
                  type="monotone"
                  dataKey="netRevenue"
                  stroke="#2855B8"
                  strokeWidth={2.5}
                  fill="url(#netRevGradient)"
                  activeDot={{ r: 6, fill: '#2855B8', stroke: '#FFFFFF', strokeWidth: 2 }}
                  isAnimationActive={!shouldReduceMotion}
                  animationBegin={240}
                  animationDuration={1100}
                  animationEasing="ease-out"
                />
              </AreaChart>
            </ResponsiveContainer>
          </AnimatedChartContainer>
        </div>
      </AnimatedCard>

      {/* Orders Volume + AOV Trend */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <AnimatedCard className="p-5 bg-white">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Invoices & Processed Volume</h3>
          <div className="h-60 w-full">
            <AnimatedChartContainer chartKey={`orders-${viewMode}`}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 5, right: 10, left: 10, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                  <XAxis dataKey="label" stroke="#94A3B8" fontSize={11} tickLine={false} />
                  <YAxis stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} />
                  <Tooltip contentStyle={{ backgroundColor: '#FFFFFF', border: '1px solid #E2E8F0', borderRadius: '10px' }} />
                  <Bar
                    dataKey="orders"
                    name="Invoices"
                    fill="#2855B8"
                    radius={[4, 4, 0, 0]}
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

        <AnimatedCard className="p-5 bg-white">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Average Order Value (AOV)</h3>
          <div className="h-60 w-full">
            <AnimatedChartContainer chartKey={`aov-${viewMode}`}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 5, right: 10, left: 10, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                  <XAxis dataKey="label" stroke="#94A3B8" fontSize={11} tickLine={false} />
                  <YAxis stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} tickFormatter={(val) => formatCompactCurrency(Number(val))} />
                  <Tooltip formatter={(val: any) => [formatCurrency(Number(val)), 'AOV']} contentStyle={{ backgroundColor: '#FFFFFF', border: '1px solid #E2E8F0', borderRadius: '10px' }} />
                  <Line
                    type="monotone"
                    dataKey="aov"
                    name={`AOV (${currencySymbol})`}
                    stroke="#7657D6"
                    strokeWidth={2.5}
                    dot={{ r: 3, fill: '#7657D6' }}
                    activeDot={{ r: 6, fill: '#7657D6', stroke: '#FFFFFF', strokeWidth: 2 }}
                    isAnimationActive={!shouldReduceMotion}
                    animationBegin={240}
                    animationDuration={1100}
                    animationEasing="ease-out"
                  />
                </LineChart>
              </ResponsiveContainer>
            </AnimatedChartContainer>
          </div>
        </AnimatedCard>
      </div>
    </AnimatedPage>
  );
};
