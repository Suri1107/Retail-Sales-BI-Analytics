import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Activity, AlertCircle, Gauge, RefreshCw, ServerCrash } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AdminApiMetricItem, adminOpsApi } from '../../api/adminUser360';
import { AnimatedCard, AnimatedChartContainer } from '../common/MotionPrimitives';
import { AnimatedCounter } from '../common/AnimatedCounter';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { useChartAnimationProps } from '../../utils/chartAnimation';

interface ApiMetricsTabProps {
  darkTheme: boolean;
}

export const ApiMetricsTab: React.FC<ApiMetricsTabProps> = ({ darkTheme }) => {
  const chartAnim = useChartAnimationProps();
  const [metrics, setMetrics] = useState<AdminApiMetricItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminOpsApi.listApiMetrics(150);
      setMetrics(res.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load API metrics.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const totals = useMemo(() => {
    let reqs = 0;
    let err4 = 0;
    let err5 = 0;
    let maxLat = 0;
    const byRoute = new Map<string, { route: string; requests: number; max_ms: number }>();

    for (const m of metrics) {
      reqs += m.request_count;
      err4 += m.error_4xx_count;
      err5 += m.error_5xx_count;
      if (m.max_latency_ms > maxLat) maxLat = m.max_latency_ms;
      const key = `${m.method} ${m.route_pattern}`;
      const prev = byRoute.get(key) || { route: key, requests: 0, max_ms: 0 };
      prev.requests += m.request_count;
      prev.max_ms = Math.max(prev.max_ms, m.max_latency_ms);
      byRoute.set(key, prev);
    }

    const chartData = Array.from(byRoute.values())
      .sort((a, b) => b.requests - a.requests)
      .slice(0, 12);

    return { reqs, err4, err5, maxLat, chartData };
  }, [metrics]);

  if (loading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState title="API Metrics Error" message={error} onRetry={load} />;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
        {[
          { label: 'Total Requests', val: totals.reqs, icon: <Activity className="w-4 h-4 text-[#2855B8] shrink-0" /> },
          { label: '4xx Client Errors', val: totals.err4, icon: <AlertCircle className="w-4 h-4 text-amber-500 shrink-0" /> },
          { label: '5xx Server Errors', val: totals.err5, icon: <ServerCrash className="w-4 h-4 text-rose-500 shrink-0" /> },
          { label: 'Max Latency (ms)', val: totals.maxLat, icon: <Gauge className="w-4 h-4 text-cyan-500 shrink-0" /> },
        ].map((k, idx) => (
          <AnimatedCard key={idx} className={`p-4 border min-w-0 overflow-hidden flex flex-col justify-between h-full ${cardBg}`}>
            <div className="flex items-center justify-between gap-2 min-w-0">
              <span className={`text-[11px] font-semibold uppercase truncate ${mutedText}`}>{k.label}</span>
              {k.icon}
            </div>
            <div className={`text-xl lg:text-2xl font-bold mt-2 font-mono tabular-nums truncate ${headText}`}>
              <AnimatedCounter value={k.val} />
            </div>
          </AnimatedCard>
        ))}
      </div>

      <AnimatedChartContainer className={`p-5 border rounded-2xl ${cardBg}`}>
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className={`text-sm font-bold ${headText}`}>Traffic by Route</h3>
            <p className={`text-xs ${mutedText}`}>Hourly aggregated request volume across endpoints</p>
          </div>
          <button onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="h-64">
          {totals.chartData.length === 0 ? (
            <div className={`h-full flex items-center justify-center text-xs ${mutedText}`}>
              No hourly API metrics recorded yet.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={totals.chartData} margin={{ top: 8, right: 16, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={darkTheme ? '#1e293b' : '#e2e8f0'} />
                <XAxis dataKey="route" tick={{ fontSize: 10, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                <YAxis tick={{ fontSize: 11, fill: darkTheme ? '#94a3b8' : '#64748b' }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: darkTheme ? '#0f172a' : '#ffffff',
                    borderColor: darkTheme ? '#334155' : '#e2e8f0',
                    borderRadius: 10,
                    fontSize: 12,
                  }}
                />
                <Bar dataKey="requests" name="Requests" fill="#2855B8" radius={[6, 6, 0, 0]} {...chartAnim} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </AnimatedChartContainer>

      <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
              <tr>
                <th className="py-3 px-4 font-semibold">Hour (UTC)</th>
                <th className="py-3 px-3 font-semibold">Method</th>
                <th className="py-3 px-3 font-semibold">Route</th>
                <th className="py-3 px-3 font-semibold text-right">Requests</th>
                <th className="py-3 px-3 font-semibold text-right">4xx / 5xx</th>
                <th className="py-3 px-3 font-semibold text-right">Avg ms</th>
                <th className="py-3 px-4 font-semibold text-right">Max ms</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/20">
              {metrics.length === 0 ? (
                <tr><td colSpan={7} className={`py-8 text-center ${mutedText}`}>No hourly metrics recorded.</td></tr>
              ) : (
                metrics.map((m, idx) => (
                  <tr key={idx}>
                    <td className={`py-2 px-4 font-mono text-[11px] ${mutedText}`}>{m.metric_hour}</td>
                    <td className="py-2 px-3 font-mono font-semibold">{m.method}</td>
                    <td className="py-2 px-3 font-mono text-[11px]">{m.route_pattern}</td>
                    <td className="py-2 px-3 text-right font-mono">{m.request_count}</td>
                    <td className="py-2 px-3 text-right font-mono">
                      {m.error_4xx_count} / {m.error_5xx_count}
                    </td>
                    <td className="py-2 px-3 text-right font-mono">{m.avg_latency_ms}</td>
                    <td className="py-2 px-4 text-right font-mono font-semibold">{m.max_latency_ms}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
