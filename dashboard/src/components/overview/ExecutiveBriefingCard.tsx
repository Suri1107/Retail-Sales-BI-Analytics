import React, { useMemo, useState } from 'react';
import { Check, Copy, Sparkles, TrendingDown, TrendingUp } from 'lucide-react';
import {
  CountryPerformanceMetric,
  DailySalesMetric,
  SalesOverview,
  SubTabType,
} from '../../types';
import { useCurrency } from '../../context/CurrencyContext';

interface ExecutiveBriefingCardProps {
  overview: SalesOverview;
  dailyTrends: DailySalesMetric[];
  countries: CountryPerformanceMetric[];
  onNavigate?: (tab: SubTabType) => void;
}

export const ExecutiveBriefingCard: React.FC<ExecutiveBriefingCardProps> = ({
  overview,
  dailyTrends,
  countries,
  onNavigate,
}) => {
  const { formatCurrency } = useCurrency();
  const [copied, setCopied] = useState(false);

  const briefing = useMemo(() => {
    const netFormatted = formatCurrency(overview.net_sales || 0);
    const ordersCount = (overview.total_orders || 0).toLocaleString();
    const returnPct = Number(overview.return_rate_pct || 0);
    const isHealthyReturn = returnPct <= 3.0;

    let trendDeltaPct: number | null = null;
    let peakDayLabel: string | null = null;
    let peakDayRev: number = 0;

    if (dailyTrends.length >= 2) {
      const mid = Math.floor(dailyTrends.length / 2);
      const firstHalf = dailyTrends.slice(0, mid).reduce((s, d) => s + Number(d.net_commercial_revenue || 0), 0);
      const secondHalf = dailyTrends.slice(mid).reduce((s, d) => s + Number(d.net_commercial_revenue || 0), 0);
      if (firstHalf > 0) {
        trendDeltaPct = ((secondHalf - firstHalf) / firstHalf) * 100;
      }
    }

    for (const d of dailyTrends) {
      const rev = Number(d.net_commercial_revenue || 0);
      if (rev > peakDayRev) {
        peakDayRev = rev;
        peakDayLabel = d.sales_date;
      }
    }

    const topCountry = countries[0];
    const parts: string[] = [
      `Net revenue stands at ${netFormatted} across ${ordersCount} orders (AOV ${formatCurrency(overview.average_order_value || 0)}).`,
    ];

    if (trendDeltaPct !== null) {
      const dir = trendDeltaPct >= 0 ? 'up' : 'down';
      parts.push(`Recent period momentum is ${dir} ${Math.abs(trendDeltaPct).toFixed(1)}%.`);
    }
    if (peakDayLabel && peakDayRev > 0) {
      parts.push(`Peak sales day was ${peakDayLabel} (${formatCurrency(peakDayRev)}).`);
    }
    if (topCountry) {
      parts.push(
        `Top market is ${topCountry.country} (${formatCurrency(topCountry.net_revenue)}).`
      );
    }
    parts.push(
      `Return rate is ${returnPct.toFixed(1)}% (${isHealthyReturn ? 'Healthy' : 'Watchout'}).`
    );

    return {
      text: parts.join(' '),
      trendDeltaPct,
      isHealthyReturn,
      returnPct,
      topCountryName: topCountry?.country || null,
    };
  }, [countries, dailyTrends, formatCurrency, overview]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(briefing.text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard permission errors
    }
  };

  return (
    <div className="rounded-2xl border border-[#DCE5F7] dark:border-blue-900/50 bg-gradient-to-r from-[#EEF4FF] via-white to-[#F4FBF9] dark:from-slate-900 dark:via-slate-900 dark:to-slate-800/90 p-4 shadow-xs min-w-0 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0 flex-1">
          <div className="w-8 h-8 rounded-xl bg-[#2855B8] text-white flex items-center justify-center shrink-0 mt-0.5 shadow-xs">
            <Sparkles className="w-4 h-4" />
          </div>
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-bold text-slate-900 dark:text-white tracking-tight">
                Executive Briefing
              </span>
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                  briefing.isHealthyReturn
                    ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30'
                    : 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30'
                }`}
              >
                Returns {briefing.returnPct.toFixed(1)}% • {briefing.isHealthyReturn ? 'Healthy' : 'Watchout'}
              </span>
              {briefing.trendDeltaPct !== null && (
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border tabular-nums ${
                    briefing.trendDeltaPct >= 0
                      ? 'bg-blue-500/10 text-[#2855B8] dark:text-blue-400 border-blue-500/25'
                      : 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/25'
                  }`}
                >
                  {briefing.trendDeltaPct >= 0 ? (
                    <TrendingUp className="w-3 h-3" />
                  ) : (
                    <TrendingDown className="w-3 h-3" />
                  )}
                  {briefing.trendDeltaPct >= 0 ? '+' : ''}
                  {briefing.trendDeltaPct.toFixed(1)}% pace
                </span>
              )}
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
              {briefing.text}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#DCE5F7] dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-200 transition-colors cursor-pointer"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-500" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copied ? 'Copied!' : 'Copy Briefing'}</span>
          </button>
          {onNavigate && (
            <button
              type="button"
              onClick={() => onNavigate('growth-lab')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Open Growth Lab</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
