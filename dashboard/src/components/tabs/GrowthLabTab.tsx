import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowUpRight,
  CheckCircle2,
  Layers,
  Package,
  RotateCcw,
  Sliders,
  Sparkles,
  Target,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ProductPerformanceMetric,
  RecommendedProduct,
  SalesOverview,
} from '../../types';
import { apiService } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import { useTheme } from '../../context/ThemeContext';
import { useSound } from '../../context/SoundContext';
import { AnimatedPage, AnimatedCard, AnimatedProgressBar } from '../common/MotionPrimitives';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { useChartAnimationProps } from '../../utils/chartAnimation';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { ProductThumbnail } from '../products/ProductThumbnail';

interface GrowthLabTabProps {
  refreshTrigger: number;
}

interface TenantGoals {
  targetRevenueGbp: number;
  targetOrders: number;
  maxReturnRatePct: number;
}

export const GrowthLabTab: React.FC<GrowthLabTabProps> = ({ refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading, tenantId, user } = useAuth();
  const { convertAmount, formatCurrency, formatCompactCurrency, currencySymbol, exchangeRate } = useCurrency();
  const { isDark } = useTheme();
  const { playSound } = useSound();
  const chartAnim = useChartAnimationProps();

  const effectiveTenant = user?.tenant_id?.startsWith('WS_') ? user.tenant_id : (tenantId || 'TENANT_DEFAULT');
  const goalsStorageKey = `retail_bi_goals_${effectiveTenant}`;

  const [overview, setOverview] = useState<SalesOverview | null>(null);
  const [products, setProducts] = useState<ProductPerformanceMetric[]>([]);
  const [selectedStockCode, setSelectedStockCode] = useState<string>('');
  const [companions, setCompanions] = useState<RecommendedProduct[]>([]);
  const [loadingCompanions, setLoadingCompanions] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // What-If Simulator Sliders
  const [priceChangePct, setPriceChangePct] = useState<number>(0);
  const [returnReductionPct, setReturnReductionPct] = useState<number>(0);
  const [repeatOrderLiftPct, setRepeatOrderLiftPct] = useState<number>(0);
  const [basketSizeLiftPct, setBasketSizeLiftPct] = useState<number>(0);

  // Bundle Builder state
  const [bundleDiscountPct, setBundleDiscountPct] = useState<number>(10);
  const [excludedCompanions, setExcludedCompanions] = useState<Record<string, boolean>>({});

  // Goals & Pace Tracker state
  const [goals, setGoals] = useState<TenantGoals>(() => {
    try {
      const saved = localStorage.getItem(`retail_bi_goals_${effectiveTenant}`);
      if (saved) return JSON.parse(saved) as TenantGoals;
    } catch {
      // Ignore storage restrictions
    }
    return { targetRevenueGbp: 500000, targetOrders: 5000, maxReturnRatePct: 3.0 };
  });

  useEffect(() => {
    try {
      localStorage.setItem(goalsStorageKey, JSON.stringify(goals));
    } catch {
      // Ignore storage restrictions
    }
  }, [goals, goalsStorageKey]);

  const loadBaseline = useCallback(async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const [ov, prodRes] = await Promise.all([
        apiService.getOverview(),
        apiService.getProducts(30, 'net_revenue').catch(() => ({ items: [], total_count: 0 })),
      ]);
      setOverview(ov);
      const prodItems = prodRes.items || [];
      setProducts(prodItems);
      if (prodItems.length > 0 && !selectedStockCode) {
        setSelectedStockCode(prodItems[0].stock_code);
      }

      // Initialize sensible default goals if none saved yet
      try {
        if (!localStorage.getItem(goalsStorageKey) && ov.net_sales > 0) {
          setGoals({
            targetRevenueGbp: Math.round(ov.net_sales * 1.15),
            targetOrders: Math.max(100, Math.round(ov.total_orders * 1.15)),
            maxReturnRatePct: Math.max(1.0, Number((ov.return_rate_pct * 0.9 || 2.5).toFixed(1))),
          });
        }
      } catch {
        // Ignore
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load Growth Lab baseline.');
    } finally {
      setLoading(false);
    }
  }, [goalsStorageKey, isAuthenticated, selectedStockCode]);

  useEffect(() => {
    if (isAuthenticated) {
      void loadBaseline();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger, loadBaseline]);

  // Load companion products whenever selectedStockCode changes
  useEffect(() => {
    if (!isAuthenticated || !selectedStockCode) return;
    let active = true;
    setLoadingCompanions(true);
    setExcludedCompanions({});
    apiService
      .getRecommendations(selectedStockCode, undefined, 4)
      .then((res) => {
        if (!active) return;
        if (res.recommendations && res.recommendations.length > 0) {
          setCompanions(res.recommendations);
        } else {
          // Graceful fallback using top catalog items
          const fallback = products
            .filter((p) => p.stock_code !== selectedStockCode)
            .slice(0, 3)
            .map((p) => ({
              stock_code: p.stock_code,
              description: p.description || 'Catalog SKU',
              affinity_score: 0.65,
              recommendation_basis: 'Catalog Co-Merchandising',
            }));
          setCompanions(fallback);
        }
      })
      .catch(() => {
        if (!active) return;
        setCompanions([]);
      })
      .finally(() => {
        if (active) setLoadingCompanions(false);
      });
    return () => {
      active = false;
    };
  }, [isAuthenticated, products, selectedStockCode]);

  const simulation = useMemo(() => {
    const baseNet = Number(overview?.net_sales || 0);
    const baseGross = Number(overview?.gross_sales || baseNet);
    const baseOrders = Number(overview?.total_orders || 0);
    const baseAov = Number(overview?.average_order_value || (baseOrders > 0 ? baseNet / baseOrders : 0));
    const baseReturnPct = Number(overview?.return_rate_pct || 0);
    const baseRefunds = Number(overview?.credit_note_refunds || Math.max(0, baseGross - baseNet));

    const priceFactor = 1 + priceChangePct / 100;
    const orderFactor = 1 + repeatOrderLiftPct / 100;
    const basketFactor = 1 + basketSizeLiftPct / 100;
    const simRefunds = baseRefunds * (1 - returnReductionPct / 100) * orderFactor;
    const returnSavings = Math.max(0, baseRefunds * orderFactor - simRefunds);

    const simGross = baseGross * priceFactor * orderFactor * basketFactor;
    const simNet = Math.max(0, simGross - simRefunds);
    const simOrders = Math.round(baseOrders * orderFactor);
    const simAov = simOrders > 0 ? simNet / simOrders : baseAov * priceFactor * basketFactor;
    const uplift = simNet - baseNet;
    const upliftPct = baseNet > 0 ? (uplift / baseNet) * 100 : 0;
    const simReturnPct = baseReturnPct * (1 - returnReductionPct / 100);

    return {
      baseNet,
      baseGross,
      baseOrders,
      baseAov,
      baseReturnPct,
      simNet,
      simGross,
      simOrders,
      simAov,
      simReturnPct,
      uplift,
      upliftPct,
      returnSavings,
      chartData: [
        {
          metric: 'Net Revenue',
          Baseline: Number(convertAmount(baseNet).toFixed(2)),
          Simulated: Number(convertAmount(simNet).toFixed(2)),
        },
        {
          metric: 'Gross Sales',
          Baseline: Number(convertAmount(baseGross).toFixed(2)),
          Simulated: Number(convertAmount(simGross).toFixed(2)),
        },
      ],
    };
  }, [basketSizeLiftPct, convertAmount, overview, priceChangePct, repeatOrderLiftPct, returnReductionPct]);

  const bundleSummary = useMemo(() => {
    const primary = products.find((p) => p.stock_code === selectedStockCode);
    const primaryPrice = Number(primary?.average_selling_price || 0);
    const activeCompanions = companions.filter((c) => !excludedCompanions[c.stock_code]);
    const companionPriceSum = activeCompanions.reduce((acc, c) => {
      const match = products.find((p) => p.stock_code === c.stock_code);
      return acc + Number(match?.average_selling_price || primaryPrice * 0.65 || 5);
    }, 0);
    const individualTotal = primaryPrice + companionPriceSum;
    const discountedPrice = individualTotal * (1 - bundleDiscountPct / 100);
    return {
      primary,
      primaryPrice,
      activeCount: activeCompanions.length,
      individualTotal,
      discountedPrice,
      savings: Math.max(0, individualTotal - discountedPrice),
    };
  }, [bundleDiscountPct, companions, excludedCompanions, products, selectedStockCode]);

  if (authLoading) return <LoadingSkeleton rows={6} className="p-6" />;
  if (!isAuthenticated) return <AuthRequiredState />;
  if (loading && !overview) return <LoadingSkeleton rows={6} className="p-6" />;
  if (error && !overview) return <ErrorState title="Growth Lab Error" message={error} onRetry={loadBaseline} />;

  const revProgressPct = goals.targetRevenueGbp > 0 ? Math.min(100, (simulation.baseNet / goals.targetRevenueGbp) * 100) : 0;
  const orderProgressPct = goals.targetOrders > 0 ? Math.min(100, (simulation.baseOrders / goals.targetOrders) * 100) : 0;
  const returnOnTarget = simulation.baseReturnPct <= goals.maxReturnRatePct;

  const paceBadge = (pct: number) => {
    if (pct >= 100) return { label: 'Ahead of Pace', cls: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30' };
    if (pct >= 75) return { label: 'On Track', cls: 'bg-blue-500/15 text-[#2855B8] dark:text-blue-400 border-blue-500/30' };
    return { label: 'Needs Attention', cls: 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30' };
  };

  const revBadge = paceBadge(revProgressPct);
  const ordBadge = paceBadge(orderProgressPct);

  return (
    <AnimatedPage className="p-6 space-y-6 max-w-[1600px] mx-auto">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-[#2855B8] dark:text-blue-400" />
            <span>Growth Lab — Revenue Simulator, Bundle Builder &amp; Pace Tracker</span>
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Interactive pricing &amp; retention modeling powered by live tenant metrics ({effectiveTenant})
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            playSound('click');
            setPriceChangePct(0);
            setReturnReductionPct(0);
            setRepeatOrderLiftPct(0);
            setBasketSizeLiftPct(0);
          }}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold text-slate-700 dark:text-slate-200 shadow-xs cursor-pointer"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>Reset Defaults</span>
        </button>
      </div>

      {/* SECTION 1: WHAT-IF REVENUE & PRICING SIMULATOR */}
      <div className="space-y-4">
        {/* Projected KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
          <AnimatedCard className="p-4 bg-white dark:bg-slate-900 border border-[#E5E9F2] dark:border-slate-800 min-w-0 overflow-hidden flex flex-col justify-between h-full">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 truncate">
              Projected Net Revenue
            </span>
            <div className="text-lg lg:text-xl xl:text-[22px] font-extrabold text-slate-900 dark:text-white tabular-nums mt-1.5 truncate">
              <AnimatedCounter value={simulation.simNet} formatter={(v) => formatCurrency(v)} />
            </div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-2 tabular-nums truncate">
              Baseline: {formatCurrency(simulation.baseNet)}
            </div>
          </AnimatedCard>

          <AnimatedCard className="p-4 bg-white dark:bg-slate-900 border border-[#E5E9F2] dark:border-slate-800 min-w-0 overflow-hidden flex flex-col justify-between h-full">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 truncate">
              Incremental Uplift
            </span>
            <div
              className={`text-lg lg:text-xl xl:text-[22px] font-extrabold tabular-nums mt-1.5 truncate ${
                simulation.uplift >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
              }`}
            >
              <AnimatedCounter
                value={simulation.uplift}
                prefix={simulation.uplift >= 0 ? '+' : ''}
                formatter={(v) => formatCurrency(v)}
              />
            </div>
            <div className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400 mt-2 flex items-center gap-1 tabular-nums">
              <ArrowUpRight className="w-3.5 h-3.5" />
              <span>{simulation.upliftPct >= 0 ? '+' : ''}{simulation.upliftPct.toFixed(1)}% vs baseline</span>
            </div>
          </AnimatedCard>

          <AnimatedCard className="p-4 bg-white dark:bg-slate-900 border border-[#E5E9F2] dark:border-slate-800 min-w-0 overflow-hidden flex flex-col justify-between h-full">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 truncate">
              Projected Avg Order Value
            </span>
            <div className="text-lg lg:text-xl xl:text-[22px] font-extrabold text-[#2855B8] dark:text-blue-400 tabular-nums mt-1.5 truncate">
              <AnimatedCounter value={simulation.simAov} formatter={(v) => formatCurrency(v)} />
            </div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-2 tabular-nums truncate">
              Baseline AOV: {formatCurrency(simulation.baseAov)}
            </div>
          </AnimatedCard>

          <AnimatedCard className="p-4 bg-white dark:bg-slate-900 border border-[#E5E9F2] dark:border-slate-800 min-w-0 overflow-hidden flex flex-col justify-between h-full">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 truncate">
              Return &amp; Refund Savings
            </span>
            <div className="text-lg lg:text-xl xl:text-[22px] font-extrabold text-[#7657D6] dark:text-violet-400 tabular-nums mt-1.5 truncate">
              <AnimatedCounter value={simulation.returnSavings} formatter={(v) => formatCurrency(v)} />
            </div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-2 tabular-nums">
              Return rate: {simulation.simReturnPct.toFixed(1)}% (was {simulation.baseReturnPct.toFixed(1)}%)
            </div>
          </AnimatedCard>
        </div>

        {/* Sliders + Baseline vs Simulated Chart */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-5 bi-card p-5 space-y-4">
            <div className="flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[#2855B8] dark:text-blue-400" />
              <h3 className="text-sm font-bold text-slate-900 dark:text-white">What-If Levers</h3>
            </div>

            {[
              { label: 'Price Change', val: priceChangePct, set: setPriceChangePct, min: -15, max: 25, unit: '%' },
              { label: 'Return Rate Reduction', val: returnReductionPct, set: setReturnReductionPct, min: 0, max: 60, unit: '%' },
              { label: 'Repeat Order Lift', val: repeatOrderLiftPct, set: setRepeatOrderLiftPct, min: 0, max: 40, unit: '%' },
              { label: 'Basket Size Lift', val: basketSizeLiftPct, set: setBasketSizeLiftPct, min: 0, max: 25, unit: '%' },
            ].map((s) => (
              <div key={s.label} className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-700 dark:text-slate-300">{s.label}</span>
                  <span className="font-mono font-bold text-[#2855B8] dark:text-blue-400 tabular-nums">
                    {s.val > 0 ? `+${s.val}` : s.val}{s.unit}
                  </span>
                </div>
                <input
                  type="range"
                  min={s.min}
                  max={s.max}
                  value={s.val}
                  onChange={(e) => s.set(Number(e.target.value))}
                  className="w-full accent-[#2855B8] cursor-pointer"
                />
              </div>
            ))}
          </div>

          <div className="lg:col-span-7 bi-card p-5 flex flex-col">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">Baseline vs. Simulated Revenue</h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">Live comparison in active currency</p>
              </div>
              <TrendingUp className="w-4 h-4 text-emerald-500" />
            </div>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={simulation.chartData} margin={{ top: 10, right: 16, left: 4, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#1e293b' : '#e2e8f0'} />
                  <XAxis dataKey="metric" tick={{ fontSize: 11, fill: isDark ? '#94a3b8' : '#64748b' }} />
                  <YAxis
                    tick={{ fontSize: 11, fill: isDark ? '#94a3b8' : '#64748b' }}
                    tickFormatter={(v) => `${currencySymbol}${Number(v).toLocaleString(undefined, { notation: 'compact' })}`}
                  />
                  <Tooltip
                    formatter={(val: number) => formatCompactCurrency(Number(val) / (exchangeRate || 1))}
                    contentStyle={{
                      backgroundColor: isDark ? '#0f172a' : '#ffffff',
                      borderColor: isDark ? '#334155' : '#e2e8f0',
                      borderRadius: 10,
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="Baseline" fill="#94A3B8" radius={[6, 6, 0, 0]} {...chartAnim} />
                  <Bar dataKey="Simulated" fill="#2855B8" radius={[6, 6, 0, 0]} {...chartAnim} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>

      {/* SECTION 2 & 3: BUNDLE BUILDER + GOALS & PACE TRACKER */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Frequently Bought Together — Bundle Builder */}
        <div className="lg:col-span-7 bi-card p-5 space-y-4 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Layers className="w-4 h-4 text-[#25B8BA]" />
              <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                Frequently Bought Together — Bundle Builder
              </h3>
            </div>
            <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400">
              ML &amp; Product Affinity
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Anchor Product
              </label>
              <select
                value={selectedStockCode}
                onChange={(e) => setSelectedStockCode(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-[#F8FAFC] dark:bg-slate-800 text-xs text-slate-800 dark:text-slate-100 outline-none"
              >
                {products.length === 0 ? (
                  <option value="">No products loaded yet</option>
                ) : (
                  products.map((p) => (
                    <option key={p.stock_code} value={p.stock_code}>
                      {p.stock_code} — {(p.description || 'SKU').slice(0, 38)} ({formatCurrency(p.average_selling_price)})
                    </option>
                  ))
                )}
              </select>
            </div>
            <div>
              <div className="flex items-center justify-between text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                <span>Bundle Combo Discount</span>
                <span className="font-mono font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
                  {bundleDiscountPct}% OFF
                </span>
              </div>
              <input
                type="range"
                min={5}
                max={20}
                value={bundleDiscountPct}
                onChange={(e) => setBundleDiscountPct(Number(e.target.value))}
                className="w-full accent-emerald-600 cursor-pointer mt-2"
              />
            </div>
          </div>

          {loadingCompanions ? (
            <LoadingSkeleton rows={3} />
          ) : companions.length === 0 ? (
            <div className="p-6 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 text-center text-xs text-slate-500 dark:text-slate-400">
              Upload and activate a dataset with multi-item orders to generate co-purchase bundles.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {companions.map((c) => {
                const included = !excludedCompanions[c.stock_code];
                const match = products.find((p) => p.stock_code === c.stock_code);
                const estPrice = Number(match?.average_selling_price || bundleSummary.primaryPrice * 0.65 || 5);
                return (
                  <button
                    key={c.stock_code}
                    type="button"
                    onClick={() =>
                      setExcludedCompanions((prev) => ({ ...prev, [c.stock_code]: !prev[c.stock_code] }))
                    }
                    className={`p-3 rounded-xl border text-left transition-all cursor-pointer min-w-0 ${
                      included
                        ? 'bg-blue-50/70 dark:bg-blue-950/30 border-[#2855B8]/40 dark:border-blue-500/40'
                        : 'bg-slate-50 dark:bg-slate-800/40 border-slate-200 dark:border-slate-700 opacity-60'
                    }`}
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <ProductThumbnail stockCode={c.stock_code} description={c.description} size="sm" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[11px] font-bold text-[#2855B8] dark:text-blue-400 truncate">
                            {c.stock_code}
                          </span>
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 tabular-nums shrink-0">
                            Score {(c.affinity_score * 100).toFixed(0)}%
                          </span>
                        </div>
                        <div className="text-xs font-semibold text-slate-800 dark:text-slate-200 truncate mt-1" title={c.description}>
                          {c.description || 'Companion SKU'}
                        </div>
                        <div className="flex items-center justify-between mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">
                          <span className="tabular-nums">{formatCurrency(estPrice)}</span>
                          <span className="font-semibold">{included ? '✓ In Bundle' : '+ Add'}</span>
                        </div>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {/* Bundle Price Summary */}
          <div className="p-4 rounded-xl bg-[#F8FAFC] dark:bg-slate-800/70 border border-[#E2E8F0] dark:border-slate-700 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              {bundleSummary.primary ? (
                <ProductThumbnail
                  stockCode={bundleSummary.primary.stock_code}
                  description={bundleSummary.primary.description}
                  size="md"
                />
              ) : (
                <Package className="w-5 h-5 text-[#2855B8] dark:text-blue-400" />
              )}
              <div>
                <div className="text-xs font-bold text-slate-900 dark:text-white">
                  Suggested Bundle Price ({1 + bundleSummary.activeCount} items)
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                  Individual total: <span className="line-through">{formatCurrency(bundleSummary.individualTotal)}</span> • Save {formatCurrency(bundleSummary.savings)}
                </div>
              </div>
            </div>
            <div className="text-xl font-extrabold font-mono text-emerald-600 dark:text-emerald-400 tabular-nums">
              {formatCurrency(bundleSummary.discountedPrice)}
            </div>
          </div>
        </div>

        {/* Goals & Target Pace Tracker */}
        <div className="lg:col-span-5 bi-card p-5 space-y-4 min-w-0">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Target className="w-4 h-4 text-[#7657D6] dark:text-violet-400" />
              <h3 className="text-sm font-bold text-slate-900 dark:text-white">Goals &amp; Target Pace Tracker</h3>
            </div>
            <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400">Saved per tenant</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label className="block text-[10px] font-semibold uppercase text-slate-500 dark:text-slate-400 mb-1">
                Target Rev (GBP)
              </label>
              <input
                type="number"
                min={1}
                value={goals.targetRevenueGbp}
                onChange={(e) => setGoals((g) => ({ ...g, targetRevenueGbp: Math.max(1, Number(e.target.value)) }))}
                className="w-full px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-[#F8FAFC] dark:bg-slate-800 text-xs font-mono tabular-nums text-slate-800 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold uppercase text-slate-500 dark:text-slate-400 mb-1">
                Target Orders
              </label>
              <input
                type="number"
                min={1}
                value={goals.targetOrders}
                onChange={(e) => setGoals((g) => ({ ...g, targetOrders: Math.max(1, Number(e.target.value)) }))}
                className="w-full px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-[#F8FAFC] dark:bg-slate-800 text-xs font-mono tabular-nums text-slate-800 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold uppercase text-slate-500 dark:text-slate-400 mb-1">
                Max Return %
              </label>
              <input
                type="number"
                min={0.1}
                step={0.1}
                value={goals.maxReturnRatePct}
                onChange={(e) => setGoals((g) => ({ ...g, maxReturnRatePct: Math.max(0.1, Number(e.target.value)) }))}
                className="w-full px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-[#F8FAFC] dark:bg-slate-800 text-xs font-mono tabular-nums text-slate-800 dark:text-slate-100"
              />
            </div>
          </div>

          <div className="space-y-4 pt-1">
            {/* Revenue Goal */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs gap-2">
                <span className="font-semibold text-slate-700 dark:text-slate-200">Net Revenue Pace</span>
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${revBadge.cls}`}>
                  {revBadge.label}
                </span>
              </div>
              <AnimatedProgressBar percentage={revProgressPct} color="#2855B8" />
              <div className="flex justify-between text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                <span>{formatCurrency(simulation.baseNet)}</span>
                <span>{revProgressPct.toFixed(1)}% of {formatCurrency(goals.targetRevenueGbp)}</span>
              </div>
            </div>

            {/* Order Volume Goal */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs gap-2">
                <span className="font-semibold text-slate-700 dark:text-slate-200">Order Volume Pace</span>
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${ordBadge.cls}`}>
                  {ordBadge.label}
                </span>
              </div>
              <AnimatedProgressBar percentage={orderProgressPct} color="#25B8BA" />
              <div className="flex justify-between text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                <span>{simulation.baseOrders.toLocaleString()} orders</span>
                <span>{orderProgressPct.toFixed(1)}% of {goals.targetOrders.toLocaleString()}</span>
              </div>
            </div>

            {/* Return Rate Ceiling */}
            <div className="p-3 rounded-xl bg-[#F8FAFC] dark:bg-slate-800/70 border border-[#E2E8F0] dark:border-slate-700 flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2">
                <CheckCircle2 className={`w-4 h-4 ${returnOnTarget ? 'text-emerald-500' : 'text-amber-500'}`} />
                <span className="font-semibold text-slate-700 dark:text-slate-200">Return Rate Guardrail</span>
              </div>
              <div className="text-right tabular-nums">
                <span className={`font-mono font-bold ${returnOnTarget ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'}`}>
                  {simulation.baseReturnPct.toFixed(1)}% / {goals.maxReturnRatePct.toFixed(1)}% max
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};
