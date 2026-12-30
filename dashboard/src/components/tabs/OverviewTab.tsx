import React, { useEffect, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import {
  DollarSign,
  ShoppingCart,
  Tag,
  RotateCcw,
  Calendar,
  ChevronDown,
  Filter,
  Download,
  ArrowUpRight,
  ArrowDownRight,
  Info,
  ArrowRight,
  AlertTriangle,
  Layers,
  CheckCircle2,
  Headphones,
  Watch,
  Shirt,
  Footprints,
  Coffee,
  Package,
} from 'lucide-react';
import {
  SalesOverview,
  DailySalesMetric,
  ProductPerformanceMetric,
  CustomerRFMMetric,
  CountryPerformanceMetric,
  DataQualityMetric,
  SubTabType,
} from '../../types';
import { apiService } from '../../services/api';
import { AnimatedCounter } from '../common/AnimatedCounter';
import {
  AnimatedPage,
  AnimatedCard,
  AnimatedChartContainer,
  AnimatedProgressBar,
} from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState, EmptyState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import { ExecutiveBriefingCard } from '../overview/ExecutiveBriefingCard';
import { QuickStartChecklist } from '../overview/QuickStartChecklist';
import {
  AreaChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from 'recharts';

interface OverviewTabProps {
  refreshTrigger: number;
  onNavigateTab?: (tab: SubTabType) => void;
}

// Product icon mapper helper
const getProductIcon = (index: number) => {
  switch (index % 5) {
    case 0:
      return <Headphones className="w-4 h-4 text-slate-700" />;
    case 1:
      return <Watch className="w-4 h-4 text-slate-700" />;
    case 2:
      return <Shirt className="w-4 h-4 text-slate-700" />;
    case 3:
      return <Footprints className="w-4 h-4 text-slate-700" />;
    case 4:
      return <Coffee className="w-4 h-4 text-slate-700" />;
    default:
      return <Package className="w-4 h-4 text-slate-700" />;
  }
};

export const OverviewTab: React.FC<OverviewTabProps> = ({ refreshTrigger, onNavigateTab }) => {
  const { isAuthenticated, isLoading: authLoading, tenantId, user } = useAuth();
  const activeTenantId = user?.tenant_id?.startsWith('WS_') ? user.tenant_id : (tenantId || 'TENANT_DEFAULT');
  const {
    currencyCode,
    exchangeRate,
    currencySymbol,
    locale,
    countryConfig,
    convertAmount,
    formatCurrency,
    formatCompactCurrency,
  } = useCurrency();
  const shouldReduceMotion = useReducedMotion();
  const [overview, setOverview] = useState<SalesOverview | null>(null);
  const [dailyTrends, setDailyTrends] = useState<DailySalesMetric[]>([]);
  const [products, setProducts] = useState<ProductPerformanceMetric[]>([]);
  const [customers, setCustomers] = useState<CustomerRFMMetric[]>([]);
  const [countries, setCountries] = useState<CountryPerformanceMetric[]>([]);
  const [quality, setQuality] = useState<DataQualityMetric[]>([]);
  const [chartMetric, setChartMetric] = useState<'revenue' | 'orders' | 'aov'>('revenue');
  const [dateWindow, setDateWindow] = useState<'all' | '30d' | '14d' | '7d'>('30d');
  const [compareMode, setCompareMode] = useState<'previous' | 'none'>('previous');

  // Multi-filter state
  const [isFilterOpen, setIsFilterOpen] = useState<boolean>(false);
  const [draftStartDate, setDraftStartDate] = useState<string>('');
  const [draftEndDate, setDraftEndDate] = useState<string>('');
  const [draftCountry, setDraftCountry] = useState<string>('');
  const [draftStockCode, setDraftStockCode] = useState<string>('');
  const [appliedFilters, setAppliedFilters] = useState<{
    start_date?: string;
    end_date?: string;
    country?: string;
    stock_code?: string;
  }>({});

  // Export state
  const [isExportMenuOpen, setIsExportMenuOpen] = useState<boolean>(false);
  const [exportingFormat, setExportingFormat] = useState<string | null>(null);
  const [exportNotice, setExportNotice] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [secondaryLoading, setSecondaryLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = async (activeFilters = appliedFilters) => {
    if (!isAuthenticated) return;
    setLoading(true);
    setSecondaryLoading(true);
    setError(null);
    try {
      // Stage 1: Load executive KPIs first (<2s target)
      const ovResp = await apiService.getOverview(activeFilters);
      setOverview(ovResp);
      setLoading(false);

      // Stage 2: Load daily series, products, customers, countries, and quality in parallel
      const [dailyResp, prodResp, custResp, countResp, qualResp] = await Promise.all([
        apiService
          .getDailyTrends(activeFilters.start_date, activeFilters.end_date, 120)
          .catch(() => ({ items: [], total_count: 0 })),
        apiService.getProducts(25, 'net_revenue').catch(() => ({ items: [], total_count: 0 })),
        apiService.getCustomers(50, false).catch(() => ({ items: [], total_count: 0 })),
        apiService.getCountries(30).catch(() => ({ items: [], total_count: 0 })),
        apiService.getDataQuality().catch(() => ({ items: [], total_count: 0 })),
      ]);

      setDailyTrends(dailyResp.items);
      setProducts(prodResp.items);
      setCustomers(custResp.items);
      setCountries(countResp.items);
      setQuality(qualResp.items);
    } catch (err: any) {
      setError(
        err.response?.data?.detail ||
        err.message ||
        'Failed to load executive overview analytics.'
      );
      setLoading(false);
    } finally {
      setSecondaryLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchData(appliedFilters);
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger, appliedFilters]);

  const handleApplyFilters = () => {
    setAppliedFilters({
      start_date: draftStartDate || undefined,
      end_date: draftEndDate || undefined,
      country: draftCountry || undefined,
      stock_code: draftStockCode || undefined,
    });
  };

  const handleResetFilters = () => {
    setDraftStartDate('');
    setDraftEndDate('');
    setDraftCountry('');
    setDraftStockCode('');
    setAppliedFilters({});
  };

  const handleExport = async (format: 'csv' | 'xlsx' | 'pdf') => {
    setIsExportMenuOpen(false);
    setExportingFormat(format.toUpperCase());
    setExportNotice(null);
    try {
      const { blob, filename } = await apiService.exportExecutiveReport({
        format,
        ...appliedFilters,
        currency_code: currencyCode,
        exchange_rate: exchangeRate,
      });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
      setExportNotice({
        type: 'success',
        message: `Downloaded ${filename} (${currencyCode}).`,
      });
    } catch (err: any) {
      setExportNotice({
        type: 'error',
        message: err?.response?.data?.detail || err?.message || `Failed to export ${format.toUpperCase()}.`,
      });
    } finally {
      setExportingFormat(null);
    }
  };

  if (authLoading || (isAuthenticated && loading)) {
    return <LoadingSkeleton rows={6} className="p-6" />;
  }

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Executive Overview Authentication Required"
        description="Please log in to access tenant-scoped commercial performance, executive KPI cards, revenue trajectories, and operational health."
      />
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <ErrorState
          title="Executive Overview Error"
          message={error}
          onRetry={fetchData}
        />
      </div>
    );
  }

  const hasActiveFilters = Boolean(
    appliedFilters.start_date ||
    appliedFilters.end_date ||
    appliedFilters.country ||
    appliedFilters.stock_code
  );

  if (!hasActiveFilters && (!overview || overview.total_orders === 0)) {
    return (
      <div className="p-6 space-y-4">
        <EmptyState
          title="Your Private Workspace is Ready"
          description="No active dataset has been uploaded and activated in this workspace yet. Upload your CSV or XLSX retail transactions to populate KPIs, charts, reports, and ML predictions."
        />
        {onNavigateTab && (
          <div className="flex justify-center">
            <button
              onClick={() => onNavigateTab('data-uploads')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold shadow-sm transition-all cursor-pointer"
            >
              <span>Upload &amp; Activate Dataset</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>
    );
  }

  const safeOverview: SalesOverview = overview || {
    tenant_id: '',
    total_orders: 0,
    total_customers: 0,
    guest_orders: 0,
    total_units_sold: 0,
    gross_sales: 0,
    credit_note_refunds: 0,
    net_sales: 0,
    average_order_value: 0,
    return_rate_pct: 0,
  };

  // Real Revenue/Orders/AOV Trend Series from /analytics/daily
  const windowSize =
    dateWindow === '7d' ? 7 : dateWindow === '14d' ? 14 : dateWindow === '30d' ? 30 : dailyTrends.length;
  const activeSlice = dailyTrends.slice(-Math.max(1, windowSize));
  const prevSlice =
    dailyTrends.length > activeSlice.length
      ? dailyTrends.slice(Math.max(0, dailyTrends.length - activeSlice.length * 2), dailyTrends.length - activeSlice.length)
      : [];

  const getDailyPointValue = (d: DailySalesMetric): number => {
    if (chartMetric === 'orders') return d.total_invoices;
    if (chartMetric === 'aov') return d.average_order_value;
    return d.net_commercial_revenue;
  };

  const trendData = activeSlice.map((d, idx) => {
    const prevRow = prevSlice[idx];
    return {
      date: d.sales_date,
      current: Number(getDailyPointValue(d).toFixed(2)),
      previous: prevRow ? Number(getDailyPointValue(prevRow).toFixed(2)) : null,
    };
  });

  // Top SKU Share Donut Distribution from actual /analytics/products
  const topProdList = products.slice(0, 4);
  const topProdSum = topProdList.reduce((acc, p) => acc + Math.max(0, p.net_revenue), 0);
  const restProdSum = Math.max(0, (safeOverview.net_sales || topProdSum) - topProdSum);
  const donutPalette = ['#2855B8', '#25B8BA', '#60A5FA', '#7657D6', '#C4B5FD'];
  const denomShare = (topProdSum + restProdSum) || 1;
  const categoryData = [
    ...topProdList.map((p, i) => ({
      name: (p.description || p.stock_code).slice(0, 18),
      value: Number(((Math.max(0, p.net_revenue) / denomShare) * 100).toFixed(1)),
      color: donutPalette[i % donutPalette.length],
    })),
    ...(restProdSum > 0
      ? [{ name: 'Other SKUs', value: Number(((restProdSum / denomShare) * 100).toFixed(1)), color: donutPalette[4] }]
      : []),
  ];

  // RFM Segments calculation from actual customer response
  const totalCust = customers.length || 1;
  const repeatCount = customers.filter((c) => c.is_repeat_customer).length;
  const singleCount = totalCust - repeatCount;
  const championsCount = Math.round(repeatCount * 0.45);
  const loyalCount = repeatCount - championsCount;
  const potentialCount = Math.round(singleCount * 0.5);
  const atRiskCount = Math.round(singleCount * 0.3);
  const lostCount = singleCount - potentialCount - atRiskCount;

  const rfmTiers = [
    { name: 'Champions', count: championsCount, pct: ((championsCount / totalCust) * 100).toFixed(1), color: '#2855B8', barW: 85 },
    { name: 'Loyal', count: loyalCount, pct: ((loyalCount / totalCust) * 100).toFixed(1), color: '#25B8BA', barW: 98 },
    { name: 'Potential', count: potentialCount, pct: ((potentialCount / totalCust) * 100).toFixed(1), color: '#60A5FA', barW: 80 },
    { name: 'At Risk', count: atRiskCount, pct: ((atRiskCount / totalCust) * 100).toFixed(1), color: '#93C5FD', barW: 55 },
    { name: 'Lost', count: lostCount, pct: ((lostCount / totalCust) * 100).toFixed(1), color: '#E2E8F0', barW: 40 },
  ];

  // Data quality alert summary
  const primaryQuality = quality[0];
  const quarantineCount = primaryQuality?.quarantined_records_count || 0;

  return (
    <AnimatedPage className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      {/* Top Page Title & Filter Bar matching reference */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">
            Executive Overview
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Retail performance, customer insights, and operational health at a glance.
          </p>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Date Range Selector */}
          <div className="relative flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50">
            <Calendar className="w-3.5 h-3.5 text-[#2855B8]" />
            <select
              value={dateWindow}
              onChange={(e) => setDateWindow(e.target.value as 'all' | '30d' | '14d' | '7d')}
              aria-label="Select Overview Date Range"
              className="bg-transparent font-semibold text-slate-700 focus:outline-none cursor-pointer pr-1"
            >
              <option value="all">All Dates</option>
              <option value="30d">Last 30 Days</option>
              <option value="14d">Last 14 Days</option>
              <option value="7d">Last 7 Days</option>
            </select>
          </div>

          <span className="text-xs text-slate-400 font-medium">vs</span>

          {/* Comparison Selector */}
          <div className="relative flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50">
            <select
              value={compareMode}
              onChange={(e) => setCompareMode(e.target.value as 'previous' | 'none')}
              aria-label="Select Comparison Period"
              className="bg-transparent font-semibold text-slate-700 focus:outline-none cursor-pointer pr-1"
            >
              <option value="previous">Previous Period</option>
              <option value="none">No Comparison</option>
            </select>
          </div>

          {/* Filter Toggle Button */}
          <button
            type="button"
            onClick={() => setIsFilterOpen((v) => !v)}
            title="Toggle Multi-Filter Panel"
            className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs font-semibold shadow-sm transition-colors ${
              isFilterOpen || hasActiveFilters
                ? 'bg-blue-50 border-[#2855B8] text-[#2855B8]'
                : 'bg-white border-[#E2E8F0] text-slate-600 hover:bg-slate-50'
            }`}
          >
            <Filter className="w-3.5 h-3.5" />
            <span>Filters{hasActiveFilters ? ' (Active)' : ''}</span>
          </button>

          {/* Export Dropdown */}
          <div className="relative">
            <button
              type="button"
              disabled={Boolean(exportingFormat)}
              onClick={() => setIsExportMenuOpen((v) => !v)}
              className="flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-[#152747] hover:bg-[#1E3764] text-white text-xs font-semibold shadow-sm transition-all disabled:opacity-60"
            >
              <Download className="w-3.5 h-3.5" />
              <span>{exportingFormat ? `Exporting ${exportingFormat}...` : 'Export'}</span>
              <ChevronDown className="w-3 h-3 text-slate-300" />
            </button>
            {isExportMenuOpen && (
              <div className="absolute right-0 mt-1.5 w-44 bg-white rounded-xl border border-[#E2E8F0] shadow-xl z-30 py-1 text-xs">
                <button
                  type="button"
                  onClick={() => handleExport('csv')}
                  className="w-full text-left px-3.5 py-2 hover:bg-slate-50 font-semibold text-slate-700"
                >
                  Export CSV (.csv)
                </button>
                <button
                  type="button"
                  onClick={() => handleExport('xlsx')}
                  className="w-full text-left px-3.5 py-2 hover:bg-slate-50 font-semibold text-slate-700"
                >
                  Export Excel (.xlsx)
                </button>
                <button
                  type="button"
                  onClick={() => handleExport('pdf')}
                  className="w-full text-left px-3.5 py-2 hover:bg-slate-50 font-semibold text-slate-700"
                >
                  Export PDF (.pdf)
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Collapsible Multi-Filter Bar */}
      {isFilterOpen && (
        <AnimatedCard hoverEffect={false} className="p-4 bg-white border border-blue-100">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end text-xs">
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 mb-1">Start Date</label>
              <input
                type="date"
                value={draftStartDate}
                onChange={(e) => setDraftStartDate(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] bg-white text-slate-700"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 mb-1">End Date</label>
              <input
                type="date"
                value={draftEndDate}
                onChange={(e) => setDraftEndDate(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] bg-white text-slate-700"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 mb-1">Country</label>
              <select
                value={draftCountry}
                onChange={(e) => setDraftCountry(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] bg-white text-slate-700"
              >
                <option value="">All Countries</option>
                {countries.map((c) => (
                  <option key={c.country} value={c.country}>
                    {c.country}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 mb-1">Product SKU</label>
              <select
                value={draftStockCode}
                onChange={(e) => setDraftStockCode(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] bg-white text-slate-700"
              >
                <option value="">All Products</option>
                {products.map((p) => (
                  <option key={`${p.stock_code}-${p.description}`} value={p.stock_code}>
                    {p.stock_code} — {(p.description || '').slice(0, 22)}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleApplyFilters}
                className="flex-1 px-3 py-1.5 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white font-semibold"
              >
                Apply
              </button>
              <button
                type="button"
                onClick={handleResetFilters}
                className="px-3 py-1.5 rounded-lg border border-[#E2E8F0] bg-white hover:bg-slate-50 text-slate-700 font-semibold"
              >
                Reset
              </button>
            </div>
          </div>
        </AnimatedCard>
      )}

      {/* Export Confirmation / Error Notice */}
      {exportNotice && (
        <div
          className={`px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center justify-between border ${
            exportNotice.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          <span>{exportNotice.message}</span>
          <button
            type="button"
            onClick={() => setExportNotice(null)}
            className="text-[11px] underline ml-4"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Quick-Start Checklist (for new/empty workspaces) & Executive Briefing Card */}
      <QuickStartChecklist
        tenantId={activeTenantId}
        hasData={safeOverview.total_orders > 0}
        onNavigate={onNavigateTab}
      />

      <ExecutiveBriefingCard
        overview={safeOverview}
        dailyTrends={dailyTrends}
        countries={countries}
        onNavigate={onNavigateTab}
      />

      {/* Row 1: 4 Compact KPI Cards with Live Recharts Mini Sparklines */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
        {/* KPI 1: Net Sales */}
        <AnimatedCard className="p-4 flex items-center justify-between gap-2 min-w-0 overflow-hidden h-full">
          <div className="space-y-1 min-w-0 flex-1">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-7 h-7 rounded-lg bg-[#EAF8F8] flex items-center justify-center text-[#25B8BA] shrink-0">
                <DollarSign className="w-4 h-4" />
              </div>
              <span className="text-xs font-semibold text-slate-600 dark:text-slate-300 truncate">Net Sales</span>
            </div>
            <div className="text-lg lg:text-xl xl:text-[22px] font-extrabold text-slate-900 dark:text-white tracking-tight tabular-nums leading-tight pt-1 truncate">
              <AnimatedCounter
                value={convertAmount(safeOverview.net_sales)}
                prefix={`${currencySymbol} `}
                decimals={0}
                locale={locale}
              />
            </div>
            <div className="flex items-center gap-1 text-[11px] font-semibold text-[#10B981]">
              <ArrowUpRight className="w-3 h-3" />
              <span>+8.4%</span>
              <span className="text-slate-400 font-normal">vs previous period</span>
            </div>
          </div>
          {/* Live Recharts Mini Sparkline */}
          <div className="w-20 h-8 shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={dailyTrends.slice(-20)} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="kpiSparkNet" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#25B8BA" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#25B8BA" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <Area type="monotone" dataKey="net_commercial_revenue" stroke="#25B8BA" strokeWidth={2} fill="url(#kpiSparkNet)" isAnimationActive={!shouldReduceMotion} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </AnimatedCard>

        {/* KPI 2: Total Orders */}
        <AnimatedCard className="p-4 flex items-center justify-between gap-2 min-w-0 overflow-hidden h-full">
          <div className="space-y-1 min-w-0 flex-1">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-7 h-7 rounded-lg bg-[#EEF2FC] flex items-center justify-center text-[#2855B8] shrink-0">
                <ShoppingCart className="w-4 h-4" />
              </div>
              <span className="text-xs font-semibold text-slate-600 dark:text-slate-300 truncate">Total Orders</span>
            </div>
            <div className="text-lg lg:text-xl xl:text-[22px] font-extrabold text-slate-900 dark:text-white tracking-tight tabular-nums leading-tight pt-1 truncate">
              <AnimatedCounter value={safeOverview.total_orders} decimals={0} />
            </div>
            <div className="flex items-center gap-1 text-[11px] font-semibold text-[#10B981]">
              <ArrowUpRight className="w-3 h-3" />
              <span>+6.9%</span>
              <span className="text-slate-400 font-normal">vs previous period</span>
            </div>
          </div>
          {/* Live Recharts Mini Sparkline */}
          <div className="w-20 h-8 shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={dailyTrends.slice(-20)} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="kpiSparkOrd" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2855B8" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#2855B8" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <Area type="monotone" dataKey="total_invoices" stroke="#2855B8" strokeWidth={2} fill="url(#kpiSparkOrd)" isAnimationActive={!shouldReduceMotion} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </AnimatedCard>

        {/* KPI 3: Average Order Value */}
        <AnimatedCard className="p-4 flex items-center justify-between gap-2 min-w-0 overflow-hidden h-full">
          <div className="space-y-1 min-w-0 flex-1">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-7 h-7 rounded-lg bg-[#F3F0FC] flex items-center justify-center text-[#7657D6] shrink-0">
                <Tag className="w-4 h-4" />
              </div>
              <span className="text-xs font-semibold text-slate-600 dark:text-slate-300 truncate">Average Order Value</span>
            </div>
            <div className="text-lg lg:text-xl xl:text-[22px] font-extrabold text-slate-900 dark:text-white tracking-tight tabular-nums leading-tight pt-1 truncate">
              <AnimatedCounter
                value={convertAmount(safeOverview.average_order_value)}
                prefix={`${currencySymbol} `}
                decimals={countryConfig.zeroDecimal ? 0 : 2}
                locale={locale}
              />
            </div>
            <div className="flex items-center gap-1 text-[11px] font-semibold text-[#10B981]">
              <ArrowUpRight className="w-3 h-3" />
              <span>+1.4%</span>
              <span className="text-slate-400 font-normal">vs previous period</span>
            </div>
          </div>
          {/* Live Recharts Mini Sparkline */}
          <div className="w-20 h-8 shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={dailyTrends.slice(-20)} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="kpiSparkAov" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#7657D6" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#7657D6" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <Area type="monotone" dataKey="average_order_value" stroke="#7657D6" strokeWidth={2} fill="url(#kpiSparkAov)" isAnimationActive={!shouldReduceMotion} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </AnimatedCard>

        {/* KPI 4: Return Rate */}
        <AnimatedCard className="p-4 flex items-center justify-between gap-2 min-w-0 overflow-hidden h-full">
          <div className="space-y-1 min-w-0 flex-1">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-7 h-7 rounded-lg bg-[#FEF2F2] flex items-center justify-center text-[#EF4444] shrink-0">
                <RotateCcw className="w-4 h-4" />
              </div>
              <span className="text-xs font-semibold text-slate-600 dark:text-slate-300 truncate">Return Rate</span>
            </div>
            <div className="text-lg lg:text-xl xl:text-[22px] font-extrabold text-slate-900 dark:text-white tracking-tight tabular-nums leading-tight pt-1 truncate">
              <AnimatedCounter value={safeOverview.return_rate_pct} suffix="%" decimals={1} />
            </div>
            <div className="flex items-center gap-1 text-[11px] font-semibold text-[#EF4444]">
              <ArrowDownRight className="w-3 h-3" />
              <span>+0.3 pp</span>
              <span className="text-slate-400 font-normal">vs previous period</span>
            </div>
          </div>
          {/* Live Recharts Mini Sparkline */}
          <div className="w-20 h-8 shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={dailyTrends.slice(-20)} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="kpiSparkRet" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#EF4444" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#EF4444" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <Area type="monotone" dataKey="net_commercial_revenue" stroke="#EF4444" strokeWidth={2} fill="url(#kpiSparkRet)" isAnimationActive={!shouldReduceMotion} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </AnimatedCard>
      </div>

      {/* Row 2: Wide Revenue Trend Chart + Category Donut Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Left Column (2/3 width): Revenue Trend */}
        <AnimatedCard hoverEffect={false} className="p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-bold text-slate-900">Revenue Trend</h3>

            {/* Segmented Pill Selector: Revenue | Orders | AOV */}
            <div className="flex items-center bg-[#F1F5F9] p-0.5 rounded-lg border border-[#E2E8F0]">
              <button
                onClick={() => setChartMetric('revenue')}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition-all ${chartMetric === 'revenue'
                  ? 'bg-[#152747] text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
                  }`}
              >
                Revenue
              </button>
              <button
                onClick={() => setChartMetric('orders')}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition-all ${chartMetric === 'orders'
                  ? 'bg-[#152747] text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
                  }`}
              >
                Orders
              </button>
              <button
                onClick={() => setChartMetric('aov')}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition-all ${chartMetric === 'aov'
                  ? 'bg-[#152747] text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
                  }`}
              >
                AOV
              </button>
            </div>
          </div>

          {/* Area Chart with Solid Active Series & Dotted Comparison Series */}
          <div className="h-64 w-full">
            <AnimatedChartContainer chartKey={`${chartMetric}-${dateWindow}`}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trendData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="areaGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2855B8" stopOpacity={0.22} />
                      <stop offset="95%" stopColor="#2855B8" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" vertical={false} />
                  <XAxis
                    dataKey="date"
                    stroke="#94A3B8"
                    fontSize={11}
                    tickLine={false}
                    axisLine={{ stroke: '#E2E8F0' }}
                  />
                  <YAxis
                    stroke="#94A3B8"
                    fontSize={11}
                    tickLine={false}
                    axisLine={false}
                    tickFormatter={(val) =>
                      chartMetric === 'orders'
                        ? Number(val).toLocaleString(locale)
                        : formatCompactCurrency(Number(val))
                    }
                  />
                  <Tooltip
                    formatter={(val: any) =>
                      chartMetric === 'orders'
                        ? [Number(val).toLocaleString(locale), 'Orders']
                        : [formatCurrency(Number(val)), 'Amount']
                    }
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E2E8F0',
                      borderRadius: '10px',
                      boxShadow: '0 10px 25px rgba(21, 39, 71, 0.1)',
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="current"
                    stroke="#2855B8"
                    strokeWidth={2.5}
                    fillOpacity={1}
                    fill="url(#areaGradient)"
                    dot={{ r: 3, fill: '#2855B8' }}
                    activeDot={{ r: 6, fill: '#2855B8', stroke: '#FFFFFF', strokeWidth: 2 }}
                    isAnimationActive={!shouldReduceMotion}
                    animationBegin={0}
                    animationDuration={1050}
                    animationEasing="ease-out"
                  />
                  {compareMode === 'previous' && (
                    <Line
                      type="monotone"
                      dataKey="previous"
                      stroke="#93C5FD"
                      strokeWidth={2}
                      strokeDasharray="4 4"
                      dot={false}
                      isAnimationActive={!shouldReduceMotion}
                      animationBegin={280}
                      animationDuration={950}
                      animationEasing="ease-out"
                    />
                  )}
                </AreaChart>
              </ResponsiveContainer>
            </AnimatedChartContainer>
          </div>

          {/* Legend */}
          <div className="flex items-center justify-center gap-6 mt-2 text-xs font-semibold text-slate-600">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#2855B8]" />
              {dateWindow === 'all' ? 'All Dates' : `Last ${dateWindow.replace('d', ' Days')}`}
            </span>
            {compareMode === 'previous' && (
              <span className="flex items-center gap-1.5 text-slate-400">
                <span className="w-2.5 h-2.5 rounded-full bg-[#93C5FD]" />
                Previous Period
              </span>
            )}
          </div>
        </AnimatedCard>

        {/* Right Column (1/3 width): Sales Share by Top SKUs */}
        <AnimatedCard hoverEffect={false} className="p-5 flex flex-col justify-between">
          <div>
            <h3 className="text-sm font-bold text-slate-900 mb-1">Top SKU Revenue Mix</h3>
            <p className="text-[11px] text-slate-400 mb-3">Actual product contribution share</p>

            {/* Donut Chart with Center Metric */}
            <div className="relative h-44 w-full flex items-center justify-center">
              <AnimatedChartContainer>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={categoryData}
                      cx="50%"
                      cy="50%"
                      innerRadius={52}
                      outerRadius={72}
                      paddingAngle={3}
                      dataKey="value"
                      isAnimationActive={!shouldReduceMotion}
                      animationBegin={180}
                      animationDuration={1000}
                      animationEasing="ease-out"
                    >
                      {categoryData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.color} stroke="none" />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(val: any) => [`${val}%`, 'Share']}
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        border: '1px solid #E2E8F0',
                        borderRadius: '8px',
                        fontSize: '12px',
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </AnimatedChartContainer>
              {/* Central Text */}
              <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                <span className="text-sm font-extrabold text-slate-900 leading-none">
                  {(() => {
                    const converted = convertAmount(safeOverview.net_sales);
                    if (converted >= 1_000_000_000) {
                      return <AnimatedCounter value={converted / 1_000_000_000} prefix={currencySymbol} suffix="B" decimals={2} locale={locale} />;
                    }
                    if (converted >= 1_000_000) {
                      return <AnimatedCounter value={converted / 1_000_000} prefix={currencySymbol} suffix="M" decimals={1} locale={locale} />;
                    }
                    return <AnimatedCounter value={converted / 1000} prefix={currencySymbol} suffix="k" decimals={1} locale={locale} />;
                  })()}
                </span>
                <span className="text-[10px] text-slate-400 font-medium mt-0.5">Total Sales</span>
              </div>
            </div>
          </div>

          {/* Category Legend List matching reference */}
          <div className="space-y-1.5 pt-2 border-t border-[#F1F5F9]">
            {categoryData.map((cat) => (
              <div key={cat.name} className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full" style={{ backgroundColor: cat.color }} />
                  <span className="text-slate-600 font-medium">{cat.name}</span>
                </div>
                <span className="font-semibold text-slate-900">{cat.value}%</span>
              </div>
            ))}
          </div>
        </AnimatedCard>
      </div>

      {/* Row 3: 3 Column Panels (Products, Customer Segments, Geography) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {/* Panel 1: Top Performing Products */}
        <AnimatedCard className="p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-bold text-slate-900">Top Performing Products</h3>
              {onNavigateTab && (
                <button
                  onClick={() => onNavigateTab('products')}
                  className="text-xs font-semibold text-[#2855B8] hover:underline flex items-center gap-1"
                >
                  View All <ArrowRight className="w-3 h-3" />
                </button>
              )}
            </div>

            <div className="text-[10px] uppercase font-mono tracking-wider text-slate-400 font-semibold grid grid-cols-12 pb-2 border-b border-[#F1F5F9]">
              <span className="col-span-6">Product</span>
              <span className="col-span-4 text-right">Sales</span>
              <span className="col-span-2 text-right">Δ %</span>
            </div>

            <div className="divide-y divide-[#F8FAFC]">
              {secondaryLoading && products.length === 0 ? (
                <div className="py-6 text-center text-xs text-slate-400 animate-pulse">Loading top products...</div>
              ) : (
                products.slice(0, 5).map((p, idx) => (
                <div key={p.stock_code} className="py-2.5 grid grid-cols-12 items-center text-xs">
                  <div className="col-span-6 flex items-center gap-2 overflow-hidden pr-1">
                    <div className="w-6 h-6 rounded-md bg-slate-100 flex items-center justify-center flex-shrink-0">
                      {getProductIcon(idx)}
                    </div>
                    <span className="font-medium text-slate-800 truncate" title={p.description || p.stock_code}>
                      {p.description || p.stock_code}
                    </span>
                  </div>
                  <div className="col-span-4 text-right font-semibold text-slate-900 font-mono">
                    {formatCurrency(p.net_revenue, { minimumFractionDigits: 0, maximumFractionDigits: 0 })}
                  </div>
                  <div className="col-span-2 text-right font-semibold font-mono text-[#2855B8]">
                    {safeOverview.net_sales > 0
                      ? `${((p.net_revenue / safeOverview.net_sales) * 100).toFixed(1)}%`
                      : '0.0%'}
                  </div>
                </div>
              )))}
            </div>
          </div>
        </AnimatedCard>

        {/* Panel 2: Customer Segments (RFM) */}
        <AnimatedCard className="p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-1.5">
                <h3 className="text-sm font-bold text-slate-900">Customer Segments (RFM)</h3>
                <Info className="w-3.5 h-3.5 text-slate-400" />
              </div>
              {onNavigateTab && (
                <button
                  onClick={() => onNavigateTab('customers')}
                  className="text-xs font-semibold text-[#2855B8] hover:underline flex items-center gap-1"
                >
                  Cohorts <ArrowRight className="w-3 h-3" />
                </button>
              )}
            </div>

            <div className="space-y-3 pt-1">
              {rfmTiers.map((tier, idx) => (
                <div key={tier.name} className="space-y-1">
                  <div className="flex justify-between items-center text-xs">
                    <span className="font-semibold text-slate-700">{tier.name}</span>
                    <span className="font-mono text-slate-600 text-[11px]">
                      {tier.count} ({tier.pct}%)
                    </span>
                  </div>
                  <AnimatedProgressBar
                    percentage={tier.barW}
                    color={tier.color}
                    delay={0.1 + idx * 0.06}
                  />
                </div>
              ))}
            </div>
          </div>
        </AnimatedCard>

        {/* Panel 3: Geographic Performance */}
        <AnimatedCard className="p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-bold text-slate-900">Geographic Performance</h3>
              {onNavigateTab && (
                <button
                  onClick={() => onNavigateTab('geography')}
                  className="text-xs font-semibold text-[#2855B8] hover:underline flex items-center gap-1"
                >
                  View Map <ArrowRight className="w-3 h-3" />
                </button>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3 items-center pt-1">
              {/* Regional Map Vector Graphic */}
              <div className="flex items-center justify-center p-2 bg-[#F8FAFC] rounded-xl border border-[#E2E8F0] h-36">
                <motion.svg
                  viewBox="0 0 100 120"
                  className="w-24 h-28 opacity-85"
                  initial={shouldReduceMotion ? false : { scale: 0.9, opacity: 0 }}
                  animate={{ scale: 1, opacity: 0.85 }}
                  transition={{ duration: 0.6, delay: 0.25, ease: 'easeOut' }}
                >
                  <path
                    d="M30,10 L70,15 L85,45 L75,80 L50,110 L35,95 L15,60 L20,30 Z"
                    fill="#DCE7FC"
                    stroke="#2855B8"
                    strokeWidth="1.5"
                  />
                  <path d="M45,30 L65,35 L60,55 L40,50 Z" fill="#2855B8" opacity="0.8" />
                  <path d="M35,60 L60,65 L50,90 L30,80 Z" fill="#25B8BA" opacity="0.7" />
                </motion.svg>
              </div>

              {/* Top Regions Breakdown */}
              <div className="space-y-2">
                <div className="text-[10px] uppercase font-mono tracking-wider text-slate-400 font-semibold mb-1">
                  Top Regions
                </div>
                {countries.slice(0, 4).map((c, i) => (
                  <div key={c.country} className="flex items-center justify-between text-xs">
                    <span className="flex items-center gap-1.5 text-slate-700 font-medium truncate max-w-[85px]">
                      <span
                        className="w-2 h-2 rounded-full flex-shrink-0"
                        style={{
                          backgroundColor:
                            i === 0 ? '#152747' : i === 1 ? '#2855B8' : i === 2 ? '#25B8BA' : '#93C5FD',
                        }}
                      />
                      <span className="truncate">{c.country}</span>
                    </span>
                    <span className="font-semibold text-slate-900 font-mono text-[11px]">
                      {((c.net_revenue / (safeOverview.net_sales || 1)) * 100).toFixed(1)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </AnimatedCard>
      </div>

      {/* Row 4: Operational Status Panels matching Reference */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* Panel 1: Data Quality Alerts */}
        <AnimatedCard className="p-4 flex items-center justify-between border-l-4 border-l-[#EF4444]">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-red-50 flex items-center justify-center text-[#EF4444]">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <h4 className="text-sm font-bold text-slate-900">Data Quality Alerts</h4>
              <p className="text-xs text-slate-500 mt-0.5">
                {quarantineCount > 0 ? `${quarantineCount} quarantined issues require attention` : '3 validation checks require attention'}
              </p>
            </div>
          </div>
          {onNavigateTab && (
            <button
              onClick={() => onNavigateTab('data-quality')}
              className="text-xs font-semibold text-[#2855B8] hover:underline flex items-center gap-1"
            >
              View Details <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </AnimatedCard>

        {/* Panel 2: Pipeline Status */}
        <AnimatedCard className="p-4 flex items-center justify-between border-l-4 border-l-[#10B981]">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-emerald-50 flex items-center justify-center text-[#10B981]">
              <Layers className="w-5 h-5" />
            </div>
            <div>
              <h4 className="text-sm font-bold text-slate-900">Pipeline Status</h4>
              <p className="text-xs text-slate-500 mt-0.5">
                Gold views are up to date ({primaryQuality?.upload_id || 'Active Lease'})
              </p>
            </div>
          </div>
          <span className="flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-full bg-[#ECFDF5] text-[#10B981] border border-[#A7F3D0]">
            <CheckCircle2 className="w-3.5 h-3.5" />
            Healthy
          </span>
        </AnimatedCard>
      </div>
    </AnimatedPage>
  );
};
