import React, { useEffect, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import { Package, Search, ArrowUpDown, Sparkles, Share2 } from 'lucide-react';
import { ProductPerformanceMetric, ProductAffinityMetric } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedPage, AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { ProductThumbnail } from '../products/ProductThumbnail';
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
  Cell,
} from 'recharts';

interface ProductsTabProps {
  refreshTrigger: number;
}

export const ProductsTab: React.FC<ProductsTabProps> = ({ refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const { formatCurrency, formatCompactCurrency } = useCurrency();
  const shouldReduceMotion = useReducedMotion();
  const [products, setProducts] = useState<ProductPerformanceMetric[]>([]);
  const [sortBy, setSortBy] = useState<'net_revenue' | 'total_quantity_sold' | 'average_selling_price'>('net_revenue');
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Market basket affinity state (Phase 3)
  const [affinityPairs, setAffinityPairs] = useState<ProductAffinityMetric[]>([]);
  const [loadingAffinity, setLoadingAffinity] = useState<boolean>(false);
  const [errorAffinity, setErrorAffinity] = useState<string | null>(null);
  const [affinitySearch, setAffinitySearch] = useState<string>('');

  const fetchProducts = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getProducts(50, sortBy);
      setProducts(resp.items);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load product velocity metrics.');
    } finally {
      setLoading(false);
    }
  };

  const fetchAffinity = async () => {
    if (!isAuthenticated) return;
    setLoadingAffinity(true);
    setErrorAffinity(null);
    try {
      const resp = await apiService.getAffinity(20);
      setAffinityPairs(resp.items);
    } catch (err: any) {
      setErrorAffinity(err.response?.data?.detail || err.message || 'Failed to load product affinity pairs.');
    } finally {
      setLoadingAffinity(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchProducts();
      fetchAffinity();
    } else {
      setLoading(false);
      setLoadingAffinity(false);
    }
  }, [isAuthenticated, refreshTrigger, sortBy]);

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Product Velocity Authentication Required"
        description="Please log in to inspect top-moving SKUs, average selling price (ASP), and return volume velocity."
      />
    );
  }

  if (error) return <div className="p-6"><ErrorState title="Product Analytics Error" message={error} onRetry={fetchProducts} /></div>;
  if (!products || products.length === 0) return <div className="p-6"><EmptyState title="No Product Records" description="No SKU velocity records found." /></div>;

  const filteredProducts = products.filter((p) => {
    const q = searchQuery.toLowerCase();
    return p.stock_code.toLowerCase().includes(q) || (p.description && p.description.toLowerCase().includes(q));
  });

  const top10 = filteredProducts.slice(0, 10).map((p) => ({
    name: p.description || p.stock_code,
    stockCode: p.stock_code,
    netRevenue: p.net_revenue,
    units: p.total_quantity_sold,
  }));

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <Package className="w-5 h-5 text-[#2855B8]" />
            Product Velocity & Merchandising
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Turnover velocity, average selling price, and SKU return ratios
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search SKU or description..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:border-[#2855B8]"
            />
          </div>

          <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs text-slate-700 shadow-sm">
            <ArrowUpDown className="w-3.5 h-3.5 text-[#2855B8]" />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as any)}
              className="bg-transparent font-semibold focus:outline-none cursor-pointer"
            >
              <option value="net_revenue">Sort: Net Revenue</option>
              <option value="total_quantity_sold">Sort: Units Sold</option>
              <option value="average_selling_price">Sort: Average Selling Price</option>
            </select>
          </div>
        </div>
      </div>

      {/* Top 10 Product Horizontal Bar Chart */}
      <AnimatedCard hoverEffect={false} className="p-5 bg-white">
        <h3 className="text-sm font-bold text-slate-900 mb-4">Top 10 SKUs by Net Commercial Revenue</h3>
        <div className="h-72 w-full">
          <AnimatedChartContainer chartKey={sortBy}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={top10} layout="vertical" margin={{ top: 8, right: 24, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" horizontal={false} />
                <XAxis type="number" stroke="#94A3B8" fontSize={11} tickLine={false} tickFormatter={(val) => formatCompactCurrency(Number(val))} />
                <YAxis
                  dataKey="stockCode"
                  type="category"
                  stroke="#64748B"
                  fontSize={12}
                  tickLine={false}
                  axisLine={false}
                  width={240}
                  tick={(props: any) => {
                    const { x, y, payload, index } = props;
                    const desc = top10[index]?.name || payload?.value || '';
                    const label = desc.length > 32 ? `${desc.slice(0, 32)}…` : desc;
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
                  labelFormatter={(_label, payload) => payload[0]?.payload?.name || ''}
                  contentStyle={{ backgroundColor: '#FFFFFF', border: '1px solid #E2E8F0', borderRadius: '10px' }}
                />
                <Bar
                  dataKey="netRevenue"
                  radius={[0, 6, 6, 0]}
                  isAnimationActive={!shouldReduceMotion}
                  animationBegin={120}
                  animationDuration={1000}
                  animationEasing="ease-out"
                >
                  {top10.map((_entry, index) => (
                    <Cell key={`cell-${index}`} fill={index === 0 ? '#2855B8' : index === 1 ? '#25B8BA' : index === 2 ? '#7657D6' : '#93C5FD'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </AnimatedChartContainer>
        </div>
      </AnimatedCard>

      {/* Product Table */}
      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
          <span className="text-xs font-semibold text-slate-700">Detailed Catalog Performance</span>
          <span className="text-xs font-mono text-slate-400">{filteredProducts.length} items</span>
        </div>

        <div className="overflow-x-auto max-h-[500px]">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
              <tr>
                <th className="py-3 px-4">Stock Code</th>
                <th className="py-3 px-4">Description</th>
                <th className="py-3 px-4 text-right">Units Sold</th>
                <th className="py-3 px-4 text-right">Gross Billings</th>
                <th className="py-3 px-4 text-right">Refund Deductions</th>
                <th className="py-3 px-4 text-right">Net Revenue</th>
                <th className="py-3 px-4 text-right">ASP</th>
                <th className="py-3 px-4 text-right">Orders</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {filteredProducts.slice(0, 30).map((p) => (
                <tr key={p.stock_code} className="hover:bg-slate-50 transition-colors">
                  <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{p.stock_code}</td>
                  <td className="py-2.5 px-4 text-slate-800 max-w-xs">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <ProductThumbnail stockCode={p.stock_code} description={p.description} size="sm" />
                      <span className="truncate font-medium" title={p.description || 'No description'}>
                        {p.description || 'No description'}
                      </span>
                    </div>
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-700">{p.total_quantity_sold.toLocaleString()}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">{formatCurrency(p.gross_revenue)}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-[#EF4444]">{p.refund_value > 0 ? `-${formatCurrency(p.refund_value)}` : formatCurrency(0)}</td>
                  <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">{formatCurrency(p.net_revenue)}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-violet-700 font-semibold">{formatCurrency(p.average_selling_price)}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">{p.orders_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </AnimatedCard>

      {/* Market Basket Co-Purchase Affinity Table (Phase 3) */}
      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-purple-600" />
              <span className="text-sm font-bold text-slate-900">Market Basket Co-Purchase Affinity Pairs</span>
              <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-purple-50 text-purple-700 border border-purple-200">
                v_gold_product_affinity
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              Top complementary SKU combinations frequently ordered in the same commercial invoice
            </p>
          </div>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Filter pair SKUs..."
              value={affinitySearch}
              onChange={(e) => setAffinitySearch(e.target.value)}
              className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:border-purple-600 w-44"
            />
          </div>
        </div>

        {loadingAffinity ? (
          <div className="p-6">
            <LoadingSkeleton rows={4} />
          </div>
        ) : errorAffinity ? (
          <div className="p-4">
            <ErrorState title="Affinity Pairs Unavailable" message={errorAffinity} onRetry={fetchAffinity} />
          </div>
        ) : affinityPairs.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-400">
            No co-purchase affinity pairs found.
          </div>
        ) : (
          <div className="overflow-x-auto max-h-[400px]">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                <tr>
                  <th className="py-3 px-4">#</th>
                  <th className="py-3 px-4">Item A (Anchor SKU)</th>
                  <th className="py-3 px-4 text-center">Relationship</th>
                  <th className="py-3 px-4">Item B (Associated SKU)</th>
                  <th className="py-3 px-4 text-right">Co-Purchase Orders</th>
                  <th className="py-3 px-4 text-center">Basket Strength</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {affinityPairs
                  .filter(
                    (pair) =>
                      !affinitySearch ||
                      pair.item_a.toLowerCase().includes(affinitySearch.toLowerCase()) ||
                      pair.item_b.toLowerCase().includes(affinitySearch.toLowerCase())
                  )
                  .map((pair, idx) => {
                    const isHigh = pair.co_purchase_count >= 50;
                    const isMed = pair.co_purchase_count >= 20;
                    return (
                      <tr key={`${pair.item_a}-${pair.item_b}-${idx}`} className="hover:bg-purple-50/30 transition-colors">
                        <td className="py-2.5 px-4 font-mono text-slate-400">{idx + 1}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-slate-900">
                          <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200">
                            {pair.item_a}
                          </span>
                        </td>
                        <td className="py-2.5 px-4 text-center">
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-purple-600 bg-purple-50 px-2 py-0.5 rounded-full">
                            <Share2 className="w-3 h-3" />
                            co-purchased
                          </span>
                        </td>
                        <td className="py-2.5 px-4 font-mono font-bold text-slate-900">
                          <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200">
                            {pair.item_b}
                          </span>
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono font-bold text-purple-700">
                          {pair.co_purchase_count.toLocaleString()} orders
                        </td>
                        <td className="py-2.5 px-4 text-center">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                              isHigh
                                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                : isMed
                                ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                : 'bg-slate-100 text-slate-600 border border-slate-200'
                            }`}
                          >
                            {isHigh ? 'High Affinity' : isMed ? 'Moderate Affinity' : 'Emerging Pair'}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
        )}
      </AnimatedCard>
    </AnimatedPage>
  );
};
