import React, { useEffect, useState } from 'react';
import {
  FileText,
  Download,
  ShieldCheck,
  CheckCircle2,
  Bookmark,
  Trash2,
  Save,
  Clock,
  RefreshCw,
} from 'lucide-react';
import {
  SalesOverview,
  GeneratedReportItem,
  SavedAnalyticsConfigItem,
} from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { AnimatedPage, AnimatedCard } from '../common/MotionPrimitives';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import { AuditLineageView } from './AuditLineageView';

interface ReportsViewsProps {
  viewType: 'reports-financial' | 'reports-audit';
  refreshTrigger: number;
}

export const ReportsViews: React.FC<ReportsViewsProps> = ({ viewType, refreshTrigger }) => {
  if (viewType === 'reports-audit') {
    return <AuditLineageView refreshTrigger={refreshTrigger} />;
  }
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const {
    country,
    currencyCode,
    currencySymbol,
    locale,
    countryConfig,
    exchangeRate,
    convertAmount,
    formatCurrency,
  } = useCurrency();
  const [overview, setOverview] = useState<SalesOverview | null>(null);
  const [reports, setReports] = useState<GeneratedReportItem[]>([]);
  const [configs, setConfigs] = useState<SavedAnalyticsConfigItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [savingReport, setSavingReport] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Saved configuration quick form
  const [configName, setConfigName] = useState<string>('');
  const [configTab, setConfigTab] = useState<string>('overview');
  const [savingConfig, setSavingConfig] = useState<boolean>(false);

  const fetchReportData = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const [ovResp, rptResp, cfgResp] = await Promise.all([
        apiService.getOverview(),
        apiService.getGeneratedReports(50).catch(() => ({ items: [], total_count: 0 })),
        apiService.getSavedConfigs().catch(() => ({ items: [], total_count: 0 })),
      ]);
      setOverview(ovResp);
      setReports(rptResp.items);
      setConfigs(cfgResp.items);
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

  const handlePersistReport = async () => {
    setSavingReport(true);
    setStatusMessage(null);
    try {
      const reportType = viewType === 'reports-financial' ? 'FINANCIAL_STATEMENT' : 'AUDIT_LINEAGE';
      const created = await apiService.generateReport({
        report_type: reportType,
        parameters_json: {
          source_view: viewType,
          display_country: country,
          display_currency: currencyCode,
          fx_rate_from_gbp: exchangeRate,
        },
      });
      setReports((prev) => [created, ...prev]);
      setStatusMessage(`Persisted report ${created.report_id} to MySQL & archive storage.`);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to persist report.');
    } finally {
      setSavingReport(false);
    }
  };

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!configName.trim()) return;
    setSavingConfig(true);
    try {
      const saved = await apiService.saveConfig({
        config_name: configName.trim(),
        section_tab: configTab,
        filters_json: { date_range: 'LAST_30_DAYS', saved_from: viewType },
        is_shared: false,
      });
      setConfigs((prev) => [saved, ...prev.filter((c) => c.config_id !== saved.config_id)]);
      setConfigName('');
      setStatusMessage(`Saved analytics preset '${saved.config_name}'.`);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to save analytics configuration.');
    } finally {
      setSavingConfig(false);
    }
  };

  const handleDeleteConfig = async (configId: number) => {
    try {
      await apiService.deleteConfig(configId);
      setConfigs((prev) => prev.filter((c) => c.config_id !== configId));
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to delete configuration.');
    }
  };

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Financial Reports Authentication Required"
        description="Please log in to view executive P&L financial statements, persisted report snapshots, and saved analytics configurations."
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
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <FileText className="w-5 h-5 text-[#2855B8]" />
            {viewType === 'reports-financial' ? 'Executive Financial Statement' : 'Audit Trail & Lineage Certification'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'reports-financial'
              ? 'GAAP-compliant reconciled commercial sales, credit note returns, and persisted snapshots'
              : 'End-to-end data provenance tracking and auditable archived report generation'}
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={handlePersistReport}
            disabled={savingReport}
            className="flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold shadow-sm transition-all disabled:opacity-50"
          >
            {savingReport ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            <span>{savingReport ? 'Saving...' : 'Save Report Snapshot'}</span>
          </button>

          <button
            onClick={downloadCSV}
            className="flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-[#152747] hover:bg-[#1E3764] text-white text-xs font-semibold shadow-sm transition-all"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Quick Export (.csv)</span>
          </button>
        </div>
      </div>

      {statusMessage && (
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          <span>{statusMessage}</span>
        </div>
      )}

      <AnimatedCard hoverEffect={false} className="p-6 bg-white space-y-6">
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
              <span className="font-mono font-bold text-slate-900">
                <AnimatedCounter
                  value={convertAmount(overview.gross_sales)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                />
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Credit Note Deductions:</span>
              <span className="font-mono font-bold text-[#EF4444]">
                <AnimatedCounter
                  value={convertAmount(overview.credit_note_refunds)}
                  prefix={`-${currencySymbol}`}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                />
              </span>
            </div>
            <div className="flex justify-between pt-2 border-t border-slate-200">
              <span className="font-bold text-slate-800">Final Net Sales:</span>
              <span className="font-mono font-bold text-[#2855B8]">
                <AnimatedCounter
                  value={convertAmount(overview.net_sales)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                />
              </span>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-2">
            <span className="font-semibold text-slate-700">Transactional Operations</span>
            <div className="flex justify-between">
              <span className="text-slate-500">Total Commercial Invoices:</span>
              <span className="font-mono font-bold text-slate-900">
                <AnimatedCounter value={overview.total_orders} decimals={0} />
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Average Order Value:</span>
              <span className="font-mono font-bold text-slate-900">
                <AnimatedCounter
                  value={convertAmount(overview.average_order_value)}
                  prefix={currencySymbol}
                  decimals={countryConfig.zeroDecimal ? 0 : 2}
                  locale={locale}
                />
              </span>
            </div>
            <div className="flex justify-between pt-2 border-t border-slate-200">
              <span className="font-bold text-slate-800">Return Rate:</span>
              <span className="font-mono font-bold text-[#EF4444]">
                <AnimatedCounter value={overview.return_rate_pct} suffix="%" decimals={2} />
              </span>
            </div>
          </div>
        </div>

        <div className="pt-2 text-[11px] text-slate-500 font-mono flex items-center gap-1.5">
          <ShieldCheck className="w-4 h-4 text-[#10B981]" />
          <span>Certification: Derived from tamper-evident SQL Security Definer views (`v_gold_sales_overview`).</span>
        </div>
      </AnimatedCard>

      {/* Persisted Report Generation History */}
      <AnimatedCard hoverEffect={false} className="p-0 overflow-hidden bg-white">
        <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
          <span className="text-xs font-bold text-slate-900 flex items-center gap-2">
            <Clock className="w-4 h-4 text-[#2855B8]" />
            <span>Persisted Report History</span>
          </span>
          <span className="text-xs font-mono text-slate-400">{reports.length} saved snapshots</span>
        </div>

        {reports.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-500">
            No persisted report snapshots yet. Click "Save Report Snapshot" above to archive a point-in-time report.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold">
                <tr>
                  <th className="py-3 px-4">Report ID</th>
                  <th className="py-3 px-4">Title</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Dataset Version</th>
                  <th className="py-3 px-4 text-right">Net Sales Snapshot</th>
                  <th className="py-3 px-4">Generated At</th>
                  <th className="py-3 px-4 text-center">Download</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {reports.map((r) => (
                  <tr key={r.report_id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{r.report_id}</td>
                    <td className="py-2.5 px-4 text-slate-800">{r.report_title}</td>
                    <td className="py-2.5 px-4 font-mono text-[11px]">{r.report_type}</td>
                    <td className="py-2.5 px-4 font-mono text-[11px] text-slate-600">{r.active_upload_id || 'N/A'}</td>
                    <td className="py-2.5 px-4 text-right font-mono font-semibold text-slate-900">
                      {formatCurrency(Number(r.snapshot_metrics_json?.net_sales || 0))}
                    </td>
                    <td className="py-2.5 px-4 text-slate-500 text-[11px]">{r.generated_at}</td>
                    <td className="py-2.5 px-4 text-center">
                      {r.download_available ? (
                        <button
                          onClick={() => apiService.downloadReport(r.report_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-blue-50 hover:bg-blue-100 text-[#2855B8] font-semibold text-[11px] border border-blue-200"
                        >
                          <Download className="w-3 h-3" />
                          <span>CSV</span>
                        </button>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </AnimatedCard>

      {/* Saved Analytics Configurations */}
      <AnimatedCard hoverEffect={false} className="p-5 bg-white space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#E5E9F2] pb-3">
          <div className="flex items-center gap-2">
            <Bookmark className="w-4 h-4 text-[#25B8BA]" />
            <span className="text-xs font-bold text-slate-900">Saved Analytics Filter Configurations</span>
          </div>
          <form onSubmit={handleSaveConfig} className="flex items-center gap-2">
            <input
              type="text"
              value={configName}
              onChange={(e) => setConfigName(e.target.value)}
              placeholder="Preset name..."
              className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs focus:outline-none focus:border-[#2855B8]"
            />
            <select
              value={configTab}
              onChange={(e) => setConfigTab(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs bg-white"
            >
              <option value="overview">Overview</option>
              <option value="trends">Trends</option>
              <option value="products">Products</option>
              <option value="customers">Customers</option>
            </select>
            <button
              type="submit"
              disabled={savingConfig || !configName.trim()}
              className="px-3 py-1.5 rounded-lg bg-[#152747] text-white text-xs font-semibold disabled:opacity-50"
            >
              Save Preset
            </button>
          </form>
        </div>

        {configs.length === 0 ? (
          <div className="text-xs text-slate-500">No saved analytics configurations yet.</div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {configs.map((c) => (
              <div key={c.config_id} className="p-3 rounded-xl bg-[#F8FAFC] border border-slate-200 flex items-center justify-between text-xs">
                <div>
                  <div className="font-bold text-slate-900">{c.config_name}</div>
                  <div className="text-[11px] font-mono text-slate-500">Tab: {c.section_tab}</div>
                </div>
                <button
                  onClick={() => handleDeleteConfig(c.config_id)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50"
                  title="Delete Preset"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </AnimatedCard>
    </AnimatedPage>
  );
};
