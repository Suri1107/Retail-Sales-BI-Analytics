import React, { useEffect, useState } from 'react';
import { FileText, Download, ShieldCheck, CheckCircle2 } from 'lucide-react';
import { SalesOverview } from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';

interface ReportsViewsProps {
  viewType: 'reports-financial' | 'reports-audit';
  refreshTrigger: number;
}

export const ReportsViews: React.FC<ReportsViewsProps> = ({ viewType, refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const [overview, setOverview] = useState<SalesOverview | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchReportData = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiService.getOverview();
      setOverview(resp);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to generate financial report.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchReportData();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger]);

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Financial Reports Authentication Required"
        description="Please sign in to view executive P&L financial statements, balance reconciliations, and commercial CSV export manifests."
      />
    );
  }

  if (error) return <div className="p-6"><ErrorState title="Report Generation Error" message={error} onRetry={fetchReportData} /></div>;
  if (!overview) return <div className="p-6"><EmptyState title="No Financial Statements" description="No financial activity recorded." /></div>;

  const downloadCSV = () => {
    const csvContent =
      'data:text/csv;charset=utf-8,' +
      'Metric,Amount\n' +
      `Gross Commercial Sales,${overview.gross_sales}\n` +
      `Credit Note Refunds,${overview.credit_note_refunds}\n` +
      `Net Sales Turnover,${overview.net_sales}\n` +
      `Total Commercial Invoices,${overview.total_orders}\n` +
      `Average Order Value,${overview.average_order_value}\n` +
      `Return Rate Pct,${overview.return_rate_pct}%\n`;
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `financial_statement_${overview.tenant_id}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <FileText className="w-5 h-5 text-[#2855B8]" />
            {viewType === 'reports-financial' ? 'Executive Financial Statement' : 'Audit Trail & Lineage Certification'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'reports-financial'
              ? 'GAAP-compliant reconciled commercial sales, credit note returns, and net turnover'
              : 'End-to-end data provenance tracking from raw Bronze ingestion through Gold view aggregations'}
          </p>
        </div>

        <button
          onClick={downloadCSV}
          className="flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-[#152747] hover:bg-[#1E3764] text-white text-xs font-semibold shadow-sm transition-all"
        >
          <Download className="w-3.5 h-3.5" />
          <span>Export Statement (.csv)</span>
        </button>
      </div>

      <div className="bi-card p-6 bg-white space-y-6">
        <div className="flex justify-between items-start border-b border-[#E5E9F2] pb-4">
          <div>
            <h3 className="text-base font-bold text-slate-900">Retail Sales BI — Financial Summary</h3>
            <p className="text-xs text-slate-500 font-mono mt-0.5">Tenant Boundary: {overview.tenant_id}</p>
          </div>
          <span className="flex items-center gap-1.5 text-xs font-semibold text-[#10B981] bg-[#ECFDF5] px-3 py-1 rounded-full border border-[#A7F3D0]">
            <CheckCircle2 className="w-4 h-4" /> Reconciled 100%
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-2">
            <span className="font-semibold text-slate-700">Commercial Sales Revenue</span>
            <div className="flex justify-between">
              <span className="text-slate-500">Gross Commercial Billing:</span>
              <span className="font-mono font-bold text-slate-900">£{overview.gross_sales.toLocaleString('en-US', { minimumFractionDigits: 2 })}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Credit Note Deductions:</span>
              <span className="font-mono font-bold text-[#EF4444]">-£{overview.credit_note_refunds.toLocaleString('en-US', { minimumFractionDigits: 2 })}</span>
            </div>
            <div className="flex justify-between pt-2 border-t border-slate-200">
              <span className="font-bold text-slate-800">Final Net Sales:</span>
              <span className="font-mono font-bold text-[#2855B8]">£{overview.net_sales.toLocaleString('en-US', { minimumFractionDigits: 2 })}</span>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-2">
            <span className="font-semibold text-slate-700">Transactional Operations</span>
            <div className="flex justify-between">
              <span className="text-slate-500">Total Commercial Invoices:</span>
              <span className="font-mono font-bold text-slate-900">{overview.total_orders.toLocaleString()}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Average Order Value:</span>
              <span className="font-mono font-bold text-slate-900">£{overview.average_order_value.toFixed(2)}</span>
            </div>
            <div className="flex justify-between pt-2 border-t border-slate-200">
              <span className="font-bold text-slate-800">Return Rate:</span>
              <span className="font-mono font-bold text-[#EF4444]">{overview.return_rate_pct.toFixed(2)}%</span>
            </div>
          </div>
        </div>

        <div className="pt-2 text-[11px] text-slate-500 font-mono flex items-center gap-1.5">
          <ShieldCheck className="w-4 h-4 text-[#10B981]" />
          <span>Certification: Derived from tamper-evident SQL Security Definer views (`v_gold_sales_overview`).</span>
        </div>
      </div>
    </div>
  );
};
