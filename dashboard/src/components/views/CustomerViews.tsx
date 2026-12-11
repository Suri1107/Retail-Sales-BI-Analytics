import React, { useEffect, useState } from 'react';
import { Users, UserCheck, Search } from 'lucide-react';
import { CustomerRFMMetric } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedPage, AnimatedCard } from '../common/MotionPrimitives';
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
  const { formatCurrency } = useCurrency();
  const [customers, setCustomers] = useState<CustomerRFMMetric[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [repeatOnly, setRepeatOnly] = useState<boolean>(viewType === 'customers-cohorts');

  const fetchCustomers = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getCustomers(100, repeatOnly);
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
  }, [isAuthenticated, refreshTrigger, repeatOnly]);

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Customer Directory Authentication Required"
        description="Please log in to inspect customer accounts, cohort retention curves, and monetary spend ranking."
      />
    );
  }

  if (error) return <div className="p-6"><ErrorState title="Customer RFM Error" message={error} onRetry={fetchCustomers} /></div>;
  if (!customers || customers.length === 0) return <div className="p-6"><EmptyState title="No Customers Found" description="No customer accounts found." /></div>;

  const filtered = customers.filter((c) =>
    c.customer_id ? String(c.customer_id).includes(search) : 'guest'.includes(search.toLowerCase())
  );

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <Users className="w-5 h-5 text-[#2855B8]" />
            {viewType === 'customers-directory' ? 'Customer Account Directory' : 'Cohort & Retention Analytics'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'customers-directory'
              ? 'Complete ledger of registered customers, commercial spend, and order history'
              : 'Repeat buyer cohort analysis and lifetime value distribution'}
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
        </div>
      </div>

      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
          <span className="text-xs font-semibold text-slate-700">Customer Records</span>
          <span className="text-xs font-mono text-slate-400">{filtered.length} customers</span>
        </div>

        <div className="overflow-x-auto max-h-[550px]">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
              <tr>
                <th className="py-3 px-4">Customer ID</th>
                <th className="py-3 px-4 text-center">Status</th>
                <th className="py-3 px-4 text-right">Orders</th>
                <th className="py-3 px-4 text-right">Units Purchased</th>
                <th className="py-3 px-4 text-right">Gross Spend</th>
                <th className="py-3 px-4 text-right">Refund Deductions</th>
                <th className="py-3 px-4 text-right">Net Value</th>
                <th className="py-3 px-4 text-right">Return Rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {filtered.map((c) => (
                <tr key={c.customer_id || Math.random()} className="hover:bg-slate-50 transition-colors">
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
                  <td className="py-2.5 px-4 text-right font-mono text-slate-700">{c.total_orders}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">{c.total_units_purchased.toLocaleString()}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-600">{formatCurrency(c.total_monetary_value)}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-[#EF4444]">{c.total_refunds > 0 ? `-${formatCurrency(c.total_refunds)}` : formatCurrency(0)}</td>
                  <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">{formatCurrency(c.net_monetary_value)}</td>
                  <td className="py-2.5 px-4 text-right font-mono text-slate-500">{c.return_rate_pct.toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </AnimatedCard>
    </AnimatedPage>
  );
};
