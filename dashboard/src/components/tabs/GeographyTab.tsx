import React, { useEffect, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import {
  Globe,
  MapPin,
  TrendingUp,
} from 'lucide-react';
import { CountryPerformanceMetric } from '../../types';
import { apiService } from '../../services/api';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import { normalizeCountryName } from '../../utils/countryIsoMap';
import { GlobalSalesMap } from './GlobalSalesMap';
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

interface GeographyTabProps {
  refreshTrigger: number;
}

export const GeographyTab: React.FC<GeographyTabProps> = ({ refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const {
    country: selectedCountry,
    currencySymbol,
    locale,
    countryConfig,
    convertAmount,
    formatCurrency,
    formatCompactCurrency,
  } = useCurrency();
  const shouldReduceMotion = useReducedMotion();
  const [countries, setCountries] = useState<CountryPerformanceMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCountries = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getCountries(50);
      setCountries(resp.items);
    } catch (err: any) {
      setError(
        err.response?.data?.detail ||
        err.message ||
        'Failed to load geographical performance analytics.'
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchCountries();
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
        title="Geographical Market Authentication Required"
        description="Please log in to inspect cross-border distribution, regional net turnover, and territorial return rates."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState
          title="Geography Analytics Error"
          message={error}
          onRetry={fetchCountries}
        />
      </div>
    );
  }

  if (!countries || countries.length === 0) {
    return (
      <div className="p-6">
        <EmptyState
          title="No Geographical Data"
          description="There are no territory records in the active dataset."
        />
      </div>
    );
  }

  const totalGlobalRevenue = countries.reduce((acc, c) => acc + c.net_revenue, 0);
  const selectedNorm = normalizeCountryName(selectedCountry);
  const domesticMetric = countries.find((c) => {
    const rowNorm = normalizeCountryName(c.country);
    if (selectedNorm.isoNumeric && rowNorm.isoNumeric) {
      return selectedNorm.isoNumeric === rowNorm.isoNumeric;
    }
    return rowNorm.canonicalName.toLowerCase() === selectedNorm.canonicalName.toLowerCase();
  });
  const domesticNet = domesticMetric?.net_revenue ?? 0;
  const domesticSharePct = totalGlobalRevenue > 0 ? (domesticNet / totalGlobalRevenue) * 100 : 0;
  const internationalNet = totalGlobalRevenue - domesticNet;
  const crossBorderSharePct = totalGlobalRevenue > 0 ? (internationalNet / totalGlobalRevenue) * 100 : 0;
  const top10 = countries.slice(0, 10);

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <Globe className="w-5 h-5 text-[#2855B8]" />
            Geographical Market Distribution
            <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-[#2855B8] border border-blue-100">
              International Markets
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Evaluate global market penetration, regional turnover, and territorial return rates
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs font-semibold text-slate-700 bg-white px-3 py-1.5 rounded-lg border border-[#E2E8F0] shadow-sm">
          <Globe className="w-3.5 h-3.5 text-[#2855B8]" />
          <span>{countries.length} Active Territories</span>
        </div>
      </div>

      {/* KPI Highlights */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5 items-stretch">
        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
            Total Global Commercial Net
          </p>
          <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tracking-tight tabular-nums leading-tight truncate">
            <AnimatedCounter
              value={convertAmount(totalGlobalRevenue)}
              prefix={currencySymbol}
              decimals={countryConfig.zeroDecimal ? 0 : 2}
              locale={locale}
              className="text-slate-900"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Total Markets</span>
            <span className="font-mono text-[#2855B8] font-bold tabular-nums">{countries.length} countries</span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate" title={`Domestic Market: ${selectedCountry}`}>
            Domestic Market: {selectedCountry}
          </p>
          <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tracking-tight tabular-nums leading-tight">
            <AnimatedCounter
              value={domesticSharePct}
              suffix="%"
              decimals={1}
              className="text-slate-900"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500">Domestic Net Value</span>
            <span className="font-mono text-[#7657D6] font-semibold tabular-nums truncate">
              {formatCurrency(domesticNet)}
            </span>
          </div>
        </AnimatedCard>

        <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">
            International Markets Net
          </p>
          <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tracking-tight tabular-nums leading-tight truncate">
            <AnimatedCounter
              value={convertAmount(internationalNet)}
              prefix={currencySymbol}
              decimals={countryConfig.zeroDecimal ? 0 : 2}
              locale={locale}
              className="text-slate-900"
            />
          </div>
          <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex items-center justify-between text-xs">
            <span className="text-slate-500">Cross-Border Share</span>
            <span className="font-mono text-emerald-600 font-bold">
              {crossBorderSharePct.toFixed(1)}%
            </span>
          </div>
        </AnimatedCard>
      </div>

      {/* Interactive Global Sales Choropleth Map (First!) */}
      <GlobalSalesMap countries={countries} />

      {/* Top 10 Countries Bar Chart */}
      <AnimatedCard hoverEffect={false} className="p-5 bg-white">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 tracking-tight flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-[#2855B8]" />
              Top 10 Global Territories by Net Revenue
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Regional ranking of commercial retail sales
            </p>
          </div>
        </div>

        <div className="h-72 w-full">
          <AnimatedChartContainer>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={top10}
                margin={{ top: 10, right: 10, left: 10, bottom: 25 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                <XAxis
                  dataKey="country"
                  stroke="#64748B"
                  fontSize={11}
                  tickLine={false}
                  interval={0}
                  angle={-20}
                  textAnchor="end"
                />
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
                    'Net Revenue',
                  ]}
                  contentStyle={{
                    backgroundColor: '#FFFFFF',
                    border: '1px solid #E2E8F0',
                    borderRadius: '10px',
                  }}
                />
                <Bar
                  dataKey="net_revenue"
                  radius={[5, 5, 0, 0]}
                  isAnimationActive={!shouldReduceMotion}
                  animationBegin={140}
                  animationDuration={950}
                  animationEasing="ease-out"
                >
                  {top10.map((_entry, index) => (
                    <Cell
                      key={`cell-${index}`}
                      fill={index === 0 ? '#2855B8' : index === 1 ? '#25B8BA' : index === 2 ? '#7657D6' : '#94A3B8'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </AnimatedChartContainer>
        </div>
      </AnimatedCard>

      {/* Full Country Ledger Table */}
      <AnimatedCard hoverEffect={false} className="p-0 bg-white overflow-hidden flex flex-col">
        <div className="p-4 border-b border-[#E2E8F0] flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <MapPin className="w-4 h-4 text-[#2855B8]" />
            Country Performance Breakdown
          </h3>
          <span className="text-xs font-mono font-medium text-slate-500">{countries.length} territories</span>
        </div>

        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-600 border-b border-[#E2E8F0] font-semibold text-[11px] uppercase tracking-wider sticky top-0">
              <tr>
                <th className="py-2.5 px-4">Country</th>
                <th className="py-2.5 px-4 text-right">Orders</th>
                <th className="py-2.5 px-4 text-right">Customers</th>
                <th className="py-2.5 px-4 text-right">Units Sold</th>
                <th className="py-2.5 px-4 text-right">Gross Rev</th>
                <th className="py-2.5 px-4 text-right">Refunds</th>
                <th className="py-2.5 px-4 text-right">Net Revenue</th>
                <th className="py-2.5 px-4 text-right">AOV</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {countries.map((c) => (
                <tr key={c.country} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-2.5 px-4 font-semibold text-slate-800 flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-[#2855B8]" />
                    {c.country}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-700">
                    {c.total_orders.toLocaleString()}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                    {c.total_customers.toLocaleString()}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                    {c.total_units_sold.toLocaleString()}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                    {formatCurrency(c.gross_revenue)}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-rose-600">
                    {c.refund_value > 0 ? `-${formatCurrency(c.refund_value)}` : formatCurrency(0)}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">
                    {formatCurrency(c.net_revenue)}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-[#7657D6] font-semibold">
                    {formatCurrency(c.average_order_value)}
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
