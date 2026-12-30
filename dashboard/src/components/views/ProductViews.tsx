import React, { useEffect, useMemo, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import { Package, Gauge, Search, ArrowUpDown, TrendingUp, X } from 'lucide-react';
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
} from 'recharts';
import { DailySalesMetric, ProductPerformanceMetric } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import { ProductThumbnail } from '../products/ProductThumbnail';

interface ProductViewsProps {
  viewType: 'products-catalog' | 'products-inventory';
  refreshTrigger: number;
}

export const ProductViews: React.FC<ProductViewsProps> = ({ viewType, refreshTrigger }) => {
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

  const [products, setProducts] = useState<ProductPerformanceMetric[]>([]);
  const [dailyTrends, setDailyTrends] = useState<DailySalesMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState<'net_revenue' | 'total_quantity_sold' | 'average_selling_price'>(
    viewType === 'products-inventory' ? 'total_quantity_sold' : 'net_revenue'
  );
  const [selectedSku, setSelectedSku] = useState<ProductPerformanceMetric | null>(null);

  useEffect(() => {
    setSortBy(viewType === 'products-inventory' ? 'total_quantity_sold' : 'net_revenue');
  }, [viewType]);

  const fetchProducts = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const [prodResp, dailyResp] = await Promise.all([
        apiService.getProducts(100, sortBy),
        apiService.getDailyTrends(undefined, undefined, 90),
      ]);
      setProducts(prodResp.items);
      setDailyTrends(dailyResp.items);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load products.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchProducts();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger, sortBy]);

  const filtered = useMemo(
    () =>
      products.filter(
        (p) =>
          p.stock_code.toLowerCase().includes(search.toLowerCase()) ||
          (p.description && p.description.toLowerCase().includes(search.toLowerCase()))
      ),
    [products, search]
  );

  // Calendar day span from actual daily sales history for real Units/Day calculation
  const activeDaySpan = useMemo(() => {
    if (!dailyTrends || dailyTrends.length === 0) return 1;
    const dates = dailyTrends.map((d) => new Date(d.sales_date).getTime()).filter((t) => !Number.isNaN(t));
    if (dates.length <= 1) return Math.max(1, dates.length);
    const minT = Math.min(...dates);
    const maxT = Math.max(...dates);
    return Math.max(1, Math.round((maxT - minT) / 86400000) + 1);
  }, [dailyTrends]);

  const velocityRows = useMemo(() => {
    const enriched = filtered.map((p) => {
      const unitsPerDay = p.total_quantity_sold / activeDaySpan;
      const unitsPerOrder = p.orders_count > 0 ? p.total_quantity_sold / p.orders_count : 0;
      return { ...p, unitsPerDay, unitsPerOrder };
    });
    const sortedRates = [...enriched].map((e) => e.unitsPerDay).sort((a, b) => a - b);
    const fastCutoff = sortedRates.length > 0 ? sortedRates[Math.floor(sortedRates.length * 0.75)] : 0;
    const slowCutoff = sortedRates.length > 0 ? sortedRates[Math.floor(sortedRates.length * 0.25)] : 0;
    return enriched.map((e, idx) => ({
      ...e,
      rank: idx + 1,
      tier:
        e.unitsPerDay >= fastCutoff && e.unitsPerDay > 0
          ? ('Fast Mover' as const)
          : e.unitsPerDay <= slowCutoff
            ? ('Slow Mover' as const)
            : ('Steady Mover' as const),
    }));
  }, [filtered, activeDaySpan]);

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Merchandising Authentication Required"
        description="Please log in to inspect catalog merchandising records, inventory metrics, and SKU velocity distribution."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState title="Products Analytics Error" message={error} onRetry={fetchProducts} />
      </div>
    );
  }

  if (!products || products.length === 0) {
    return (
      <div className="p-6">
        <EmptyState title="No Products Found" description="No SKU velocity records found." />
      </div>
    );
  }

  const totalCatalogNet = products.reduce((s, p) => s + p.net_revenue, 0);
  const totalCatalogGross = products.reduce((s, p) => s + p.gross_revenue, 0);
  const totalCatalogRefund = products.reduce((s, p) => s + p.refund_value, 0);
  const totalCatalogUnits = products.reduce((s, p) => s + p.total_quantity_sold, 0);
  const totalCatalogOrders = products.reduce((s, p) => s + p.orders_count, 0);
  const weightedAsp = totalCatalogUnits > 0 ? totalCatalogGross / totalCatalogUnits : 0;
  const top10Catalog = products.slice(0, 10);

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            {viewType === 'products-catalog' ? (
              <Package className="w-5 h-5 text-[#2855B8]" />
            ) : (
              <Gauge className="w-5 h-5 text-[#25B8BA]" />
            )}
            {viewType === 'products-catalog' ? 'Merchandising Catalog' : 'Velocity Analysis & Demand'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'products-catalog'
              ? 'SKU pricing directory, product revenue contribution, and click-to-inspect SKU details'
              : 'Units per calendar day, units per order, demand trends, and fast/slow mover rankings'}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search catalog SKU..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs focus:outline-none focus:border-[#2855B8]"
            />
          </div>

          <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs text-slate-700">
            <ArrowUpDown className="w-3.5 h-3.5 text-[#2855B8]" />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as any)}
              className="bg-transparent font-medium focus:outline-none cursor-pointer"
            >
              <option value="net_revenue">Sort: Net Revenue</option>
              <option value="total_quantity_sold">Sort: Units Sold</option>
              <option value="average_selling_price">Sort: Average Selling Price</option>
            </select>
          </div>
        </div>
      </div>

      {viewType === 'products-catalog' ? (
        <>
          {/* Merchandising KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 items-stretch">
            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Catalog SKUs Loaded</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tabular-nums leading-tight">
                <AnimatedCounter value={products.length} decimals={0} className="text-slate-900" />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Filtered</span>
                <span className="font-mono font-semibold text-[#2855B8] tabular-nums">{filtered.length} SKUs</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Catalog Net Revenue</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#2855B8] tabular-nums leading-tight truncate">
                <AnimatedCounter
                  value={convertAmount(totalCatalogNet)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-[#2855B8]"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Top SKU Share</span>
                <span className="font-mono font-semibold text-emerald-600 tabular-nums">
                  {totalCatalogNet > 0 && products[0]
                    ? `${((products[0].net_revenue / totalCatalogNet) * 100).toFixed(1)}%`
                    : '0.0%'}
                </span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Weighted Selling Price</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#7657D6] tabular-nums leading-tight truncate">
                <AnimatedCounter
                  value={convertAmount(weightedAsp)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-[#7657D6]"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Avg Unit Price</span>
                <span className="font-mono font-semibold text-slate-700">Catalog-wide</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Catalog Refund Impact</p>
              <div className="mt-2 text-2xl font-bold text-rose-600">
                <AnimatedCounter
                  value={convertAmount(totalCatalogRefund)}
                  prefix={`-${currencySymbol}`}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                  className="text-rose-600"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Return % of Gross</span>
                <span className="font-mono font-semibold text-rose-600">
                  {totalCatalogGross > 0 ? `${((totalCatalogRefund / totalCatalogGross) * 100).toFixed(2)}%` : '0.00%'}
                </span>
              </div>
            </AnimatedCard>
          </div>

          {/* SKU Contribution Bar Chart */}
          <AnimatedCard hoverEffect={false} className="p-5 bg-white">
            <h3 className="text-sm font-bold text-slate-900 mb-1">Top 10 SKU Revenue Contribution</h3>
            <p className="text-xs text-slate-500 mb-4">
              Net revenue distribution across highest-contributing catalog items (click any table row to inspect)
            </p>
            <div className="h-72 w-full">
              <AnimatedChartContainer>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={top10Catalog} layout="vertical" margin={{ top: 8, right: 24, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" horizontal={false} />
                    <XAxis
                      type="number"
                      stroke="#94A3B8"
                      fontSize={11}
                      tickFormatter={(v) => formatCompactCurrency(Number(v))}
                    />
                    <YAxis
                      type="category"
                      dataKey="stock_code"
                      stroke="#64748B"
                      fontSize={11}
                      tickLine={false}
                      axisLine={false}
                      width={240}
                      tick={(props: any) => {
                        const { x, y, payload, index } = props;
                        const row = top10Catalog[index];
                        const raw = row?.description ? `${row.description}` : payload?.value || '';
                        const label = raw.length > 32 ? `${raw.slice(0, 32)}…` : raw;
                        return (
                          <text
                            x={Math.max(4, (x ?? 240) - 234)}
                            y={y}
                            dy={4}
                            textAnchor="start"
                            fill="#475569"
                            fontSize={11.5}
                            fontWeight={600}
                          >
                            {label}
                          </text>
                        );
                      }}
                    />
                    <Tooltip
                      formatter={(val: any) => [formatCurrency(Number(val)), 'Net Revenue']}
                      contentStyle={{ backgroundColor: '#fff', border: '1px solid #E2E8F0', borderRadius: '10px' }}
                    />
                    <Bar dataKey="net_revenue" radius={[0, 5, 5, 0]} isAnimationActive={!shouldReduceMotion}>
                      {top10Catalog.map((_e, idx) => (
                        <Cell key={idx} fill={idx < 3 ? '#2855B8' : idx < 6 ? '#25B8BA' : '#94A3B8'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </AnimatedChartContainer>
            </div>
          </AnimatedCard>

          {/* Product Details Inspector (if selected) */}
          {selectedSku && (
            <AnimatedCard className="p-5 bg-blue-50/40 border-blue-200">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <span className="text-[10px] font-mono font-bold uppercase px-2 py-0.5 rounded bg-blue-100 text-[#2855B8]">
                    SKU Detail · {selectedSku.stock_code}
                  </span>
                  <h4 className="text-sm font-bold text-slate-900 mt-1.5">
                    {selectedSku.description || 'No description'}
                  </h4>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedSku(null)}
                  className="p-1 rounded hover:bg-white text-slate-500"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mt-4 text-xs">
                <div className="bg-white p-3 rounded-lg border border-blue-100">
                  <div className="text-slate-500">Net Revenue</div>
                  <div className="font-mono font-bold text-[#2855B8] mt-0.5">{formatCurrency(selectedSku.net_revenue)}</div>
                </div>
                <div className="bg-white p-3 rounded-lg border border-blue-100">
                  <div className="text-slate-500">Catalog Share</div>
                  <div className="font-mono font-bold text-slate-900 mt-0.5">
                    {totalCatalogNet > 0 ? `${((selectedSku.net_revenue / totalCatalogNet) * 100).toFixed(2)}%` : '0.00%'}
                  </div>
                </div>
                <div className="bg-white p-3 rounded-lg border border-blue-100">
                  <div className="text-slate-500">Avg Selling Price</div>
                  <div className="font-mono font-bold text-[#7657D6] mt-0.5">
                    {formatCurrency(selectedSku.average_selling_price)}
                  </div>
                </div>
                <div className="bg-white p-3 rounded-lg border border-blue-100">
                  <div className="text-slate-500">Units / Orders</div>
                  <div className="font-mono font-bold text-slate-800 mt-0.5">
                    {selectedSku.total_quantity_sold.toLocaleString()} / {selectedSku.orders_count.toLocaleString()}
                  </div>
                </div>
                <div className="bg-white p-3 rounded-lg border border-blue-100">
                  <div className="text-slate-500">Refunds</div>
                  <div className="font-mono font-bold text-rose-600 mt-0.5">
                    -{formatCurrency(selectedSku.refund_value)}
                  </div>
                </div>
              </div>
            </AnimatedCard>
          )}

          {/* Merchandising SKU Directory */}
          <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Merchandising SKU Directory</span>
              <span className="text-xs font-mono text-slate-400">{filtered.length} SKUs</span>
            </div>
            <div className="overflow-x-auto max-h-[460px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-3 px-4">Stock Code</th>
                    <th className="py-3 px-4">Product Description</th>
                    <th className="py-3 px-4 text-right">ASP</th>
                    <th className="py-3 px-4 text-right">Gross Billing</th>
                    <th className="py-3 px-4 text-right">Refunds</th>
                    <th className="py-3 px-4 text-right">Net Revenue</th>
                    <th className="py-3 px-4 text-right">Share %</th>
                    <th className="py-3 px-4 text-right">Orders</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {filtered.map((p) => (
                    <tr
                      key={`${p.stock_code}-${p.description}`}
                      onClick={() => setSelectedSku(p)}
                      className="hover:bg-blue-50/40 cursor-pointer transition-colors"
                    >
                      <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{p.stock_code}</td>
                      <td className="py-2.5 px-4 text-slate-800 max-w-sm">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <ProductThumbnail stockCode={p.stock_code} description={p.description} size="sm" />
                          <span className="truncate font-medium" title={p.description || 'No description'}>
                            {p.description || 'No description'}
                          </span>
                        </div>
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-violet-700 font-semibold">
                        {formatCurrency(p.average_selling_price)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">{formatCurrency(p.gross_revenue)}</td>
                      <td className="py-2.5 px-4 text-right font-mono text-rose-600">
                        {p.refund_value > 0 ? `-${formatCurrency(p.refund_value)}` : formatCurrency(0)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">
                        {formatCurrency(p.net_revenue)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">
                        {totalCatalogNet > 0 ? `${((p.net_revenue / totalCatalogNet) * 100).toFixed(2)}%` : '0.00%'}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">{p.orders_count.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </AnimatedCard>
        </>
      ) : (
        <>
          {/* Velocity Analysis KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 items-stretch">
            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Selling Window Span</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-slate-900 tabular-nums leading-tight">
                <AnimatedCounter value={activeDaySpan} suffix=" days" decimals={0} className="text-slate-900" />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Observed Dates</span>
                <span className="font-mono font-semibold text-[#2855B8] tabular-nums">{dailyTrends.length} days</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Catalog Units / Day</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#25B8BA] tabular-nums leading-tight">
                <AnimatedCounter
                  value={totalCatalogUnits / activeDaySpan}
                  decimals={1}
                  className="text-[#25B8BA]"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between gap-2 text-xs">
                <span className="text-slate-500">Total Units Sold</span>
                <span className="font-mono font-semibold text-slate-700 tabular-nums">{totalCatalogUnits.toLocaleString()}</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white min-w-0 overflow-hidden flex flex-col justify-between h-full">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate">Avg Units / Order</p>
              <div className="mt-2 text-lg lg:text-xl xl:text-[22px] font-bold text-[#2855B8] tabular-nums leading-tight">
                <AnimatedCounter
                  value={totalCatalogOrders > 0 ? totalCatalogUnits / totalCatalogOrders : 0}
                  decimals={1}
                  className="text-[#2855B8]"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">SKU Basket Depth</span>
                <span className="font-mono font-semibold text-slate-700">Commercial</span>
              </div>
            </AnimatedCard>

            <AnimatedCard className="p-5 bg-white">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Fast-Mover SKUs</p>
              <div className="mt-2 text-2xl font-bold text-emerald-700">
                <AnimatedCounter
                  value={velocityRows.filter((r) => r.tier === 'Fast Mover').length}
                  decimals={0}
                  className="text-emerald-700"
                />
              </div>
              <div className="mt-4 pt-3 border-t border-[#F1F5F9] flex justify-between text-xs">
                <span className="text-slate-500">Top Quartile</span>
                <span className="font-mono font-semibold text-emerald-600">High Demand</span>
              </div>
            </AnimatedCard>
          </div>

          {/* Daily Unit Demand Trend Chart */}
          <AnimatedCard hoverEffect={false} className="p-5 bg-white">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-1">
              <TrendingUp className="w-4 h-4 text-[#25B8BA]" />
              Daily Unit Demand Velocity
            </h3>
            <p className="text-xs text-slate-500 mb-4">
              Units sold per calendar day across active selling dates
            </p>
            <div className="h-64 w-full">
              <AnimatedChartContainer>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={dailyTrends} margin={{ top: 10, right: 20, left: 10, bottom: 10 }}>
                    <defs>
                      <linearGradient id="velGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#25B8BA" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#25B8BA" stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                    <XAxis dataKey="sales_date" stroke="#64748B" fontSize={11} tickLine={false} minTickGap={24} />
                    <YAxis stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} />
                    <Tooltip
                      formatter={(val: any) => [`${Number(val).toLocaleString()} units`, 'Units Sold']}
                      contentStyle={{ backgroundColor: '#fff', border: '1px solid #E2E8F0', borderRadius: '10px' }}
                    />
                    <Area
                      type="monotone"
                      dataKey="total_units_sold"
                      stroke="#25B8BA"
                      strokeWidth={2}
                      fill="url(#velGrad)"
                      isAnimationActive={!shouldReduceMotion}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </AnimatedChartContainer>
            </div>
          </AnimatedCard>

          {/* Velocity Rankings Table */}
          <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">SKU Velocity Rankings (Fast / Steady / Slow Movers)</span>
              <span className="text-xs font-mono text-slate-400">{velocityRows.length} SKUs ranked</span>
            </div>
            <div className="overflow-x-auto max-h-[460px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-3 px-4">Rank</th>
                    <th className="py-3 px-4">Stock Code</th>
                    <th className="py-3 px-4">Description</th>
                    <th className="py-3 px-4 text-center">Velocity Tier</th>
                    <th className="py-3 px-4 text-right">Units / Day</th>
                    <th className="py-3 px-4 text-right">Units / Order</th>
                    <th className="py-3 px-4 text-right">Total Units</th>
                    <th className="py-3 px-4 text-right">Orders</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {velocityRows.map((p) => (
                    <tr key={`${p.stock_code}-${p.description}`} className="hover:bg-slate-50 transition-colors">
                      <td className="py-2.5 px-4 font-mono text-slate-500">#{p.rank}</td>
                      <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{p.stock_code}</td>
                      <td className="py-2.5 px-4 text-slate-800 max-w-sm">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <ProductThumbnail stockCode={p.stock_code} description={p.description} size="sm" />
                          <span className="truncate font-medium" title={p.description || 'No description'}>
                            {p.description || 'No description'}
                          </span>
                        </div>
                      </td>
                      <td className="py-2.5 px-4 text-center">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                            p.tier === 'Fast Mover'
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : p.tier === 'Slow Mover'
                                ? 'bg-amber-50 text-amber-700 border-amber-200'
                                : 'bg-blue-50 text-[#2855B8] border-blue-200'
                          }`}
                        >
                          {p.tier}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">
                        {p.unitsPerDay.toFixed(2)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-[#7657D6] font-semibold">
                        {p.unitsPerOrder.toFixed(1)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-700">
                        {p.total_quantity_sold.toLocaleString()}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-slate-600">{p.orders_count.toLocaleString()}</td>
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
