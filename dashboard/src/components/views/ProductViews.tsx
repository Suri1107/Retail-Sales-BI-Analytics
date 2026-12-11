import React, { useEffect, useState } from 'react';
import { Package, Search, ArrowUpDown } from 'lucide-react';
import { ProductPerformanceMetric } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedPage, AnimatedCard } from '../common/MotionPrimitives';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';

interface ProductViewsProps {
  viewType: 'products-catalog' | 'products-inventory';
  refreshTrigger: number;
}

export const ProductViews: React.FC<ProductViewsProps> = ({ viewType, refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const { formatCurrency } = useCurrency();
  const [products, setProducts] = useState<ProductPerformanceMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState<'net_revenue' | 'total_quantity_sold' | 'average_selling_price'>('net_revenue');

  const fetchProducts = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getProducts(50, sortBy);
      setProducts(resp.items);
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

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Merchandising Authentication Required"
        description="Please log in to inspect catalog merchandising records, inventory metrics, and SKU velocity distribution."
      />
    );
  }

  if (error) return <div className="p-6"><ErrorState title="Products Analytics Error" message={error} onRetry={fetchProducts} /></div>;
  if (!products || products.length === 0) return <div className="p-6"><EmptyState title="No Products Found" description="No SKU velocity records found." /></div>;

  const filtered = products.filter(
    (p) =>
      p.stock_code.toLowerCase().includes(search.toLowerCase()) ||
      (p.description && p.description.toLowerCase().includes(search.toLowerCase()))
  );

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <Package className="w-5 h-5 text-[#2855B8]" />
            {viewType === 'products-catalog' ? 'Merchandising Catalog' : 'Velocity & Inventory Demand'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'products-catalog'
              ? 'Catalog-level commercial turnover, pricing stability, and return impact'
              : 'SKU velocity rankings and units sold per commercial transaction'}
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

      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
          <span className="text-xs font-semibold text-slate-700">Catalog SKUs</span>
          <span className="text-xs font-mono text-slate-400">{filtered.length} items</span>
        </div>

        <div className="overflow-x-auto max-h-[550px]">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
              <tr>
                <th className="py-3 px-4">Stock Code</th>
                <th className="py-3 px-4">Description</th>
                <th className="py-3 px-4 text-right">Units Sold</th>
                <th className="py-3 px-4 text-right">Gross Billing</th>
                <th className="py-3 px-4 text-right">Refund Deductions</th>
                <th className="py-3 px-4 text-right">Net Revenue</th>
                <th className="py-3 px-4 text-right">ASP</th>
                <th className="py-3 px-4 text-right">Orders</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {filtered.map((p) => (
                <tr key={p.stock_code} className="hover:bg-slate-50 transition-colors">
                  <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{p.stock_code}</td>
                  <td className="py-2.5 px-4 text-slate-800 max-w-sm truncate">{p.description || 'No description'}</td>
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
    </AnimatedPage>
  );
};
