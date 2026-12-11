import React, { useEffect, useState } from 'react';
import { ShoppingCart, DollarSign, Calendar, Search } from 'lucide-react';
import { DailySalesMetric } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedPage, AnimatedCard } from '../common/MotionPrimitives';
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
  const { formatCurrency } = useCurrency();
  const [dailyData, setDailyData] = useState<DailySalesMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState('');

  const fetchSalesData = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getDailyTrends(undefined, undefined, 60);
      setDailyData(resp.items);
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

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Commercial Sales Authentication Required"
        description="Please log in to inspect orders, fulfillment records, and revenue reconciliation ledger."
      />
    );
  }

  if (error) return <div className="p-6"><ErrorState title="Sales Analytics Error" message={error} onRetry={fetchSalesData} /></div>;
  if (!dailyData || dailyData.length === 0) return <div className="p-6"><EmptyState title="No Sales Transactions" description="No daily sales logs found." /></div>;

  const filtered = dailyData.filter((d) => d.sales_date.includes(searchTerm));

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            {viewType === 'sales-orders' ? <ShoppingCart className="w-5 h-5 text-[#2855B8]" /> : <DollarSign className="w-5 h-5 text-[#25B8BA]" />}
            {viewType === 'sales-orders' ? 'Commercial Orders Ledger' : 'Revenue Reconciliation Ledger'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'sales-orders'
              ? 'Audited daily invoice volume, units sold, and guest checkout transactions'
              : 'Reconciliation of gross billings against credit note deductions and net commercial turnover'}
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

      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
          <span className="text-xs font-semibold text-slate-700">Daily Sales Audit Trail</span>
          <span className="text-xs font-mono text-slate-400">{filtered.length} dates recorded</span>
        </div>

        <div className="overflow-x-auto max-h-[550px]">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
              <tr>
                <th className="py-3 px-4">Sales Date</th>
                <th className="py-3 px-4 text-right">Invoices</th>
                <th className="py-3 px-4 text-right">Customers</th>
                <th className="py-3 px-4 text-right">Units Sold</th>
                <th className="py-3 px-4 text-right">Gross Billing</th>
                <th className="py-3 px-4 text-right">Refund Deductions</th>
                <th className="py-3 px-4 text-right">Net Revenue</th>
                <th className="py-3 px-4 text-right">AOV</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {filtered.map((row) => (
                <tr key={row.sales_date} className="hover:bg-slate-50 transition-colors">
                  <td className="py-2.5 px-4 font-mono font-medium text-slate-700 flex items-center gap-1.5">
                    <Calendar className="w-3.5 h-3.5 text-slate-400" />
                    {row.sales_date}
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-700">{row.total_invoices}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">{row.total_customers}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-700">{row.total_units_sold.toLocaleString()}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">{formatCurrency(row.gross_commercial_revenue)}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-[#EF4444]">{row.credit_note_refunds > 0 ? `-${formatCurrency(row.credit_note_refunds)}` : formatCurrency(0)}</td>
                  <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">{formatCurrency(row.net_commercial_revenue)}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-[#2855B8] font-semibold">{formatCurrency(row.average_order_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </AnimatedCard>
    </AnimatedPage>
  );
};
