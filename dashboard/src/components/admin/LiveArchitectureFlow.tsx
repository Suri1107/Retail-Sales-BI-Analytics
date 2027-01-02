import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import {
  Activity,
  Cpu,
  Database,
  Gauge,
  KeyRound,
  Layers,
  Monitor,
  Pause,
  Play,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  Zap,
} from 'lucide-react';
import {
  adminOpsApi,
  AdminApiMetricItem,
  DataLineageResponse,
} from '../../api/adminUser360';
import { useSound } from '../../context/SoundContext';

interface LiveArchitectureFlowProps {
  darkTheme: boolean;
  lineageData?: DataLineageResponse | null;
}

type FlowHealth = 'healthy' | 'elevated' | 'error';

interface FlowNodeDef {
  id: string;
  title: string;
  subtitle: string;
  col: number;
  row: number;
  metric: string;
  badge: string;
  lane: 'request' | 'response' | 'storage';
  icon: React.ComponentType<{ className?: string }>;
  description: string;
  filesAndEndpoints: string[];
  securityNote: string;
}

export const LiveArchitectureFlow: React.FC<LiveArchitectureFlowProps> = ({
  darkTheme,
  lineageData,
}) => {
  const { playSound } = useSound();
  const shouldReduceMotion = useReducedMotion();
  const isMountedRef = useRef<boolean>(true);
  const [metrics, setMetrics] = useState<AdminApiMetricItem[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [isPlaying, setIsPlaying] = useState<boolean>(
    () => !(typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches)
  );
  const [speed, setSpeed] = useState<'normal' | 'fast'>('normal');
  const [selectedNodeId, setSelectedNodeId] = useState<string>('middleware');

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (shouldReduceMotion) {
      setIsPlaying(false);
    }
  }, [shouldReduceMotion]);

  const cardBg = darkTheme
    ? 'bg-slate-900 border-slate-800 text-slate-100'
    : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme
    ? 'bg-slate-800/70 border-slate-700 text-slate-200'
    : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const loadMetrics = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminOpsApi.listApiMetrics(50);
      if (isMountedRef.current) {
        setMetrics(Array.isArray(res?.items) ? res.items : []);
      }
    } catch {
      // Keep graceful fallback when hourly metrics are empty or restricted
    } finally {
      if (isMountedRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadMetrics();
  }, [loadMetrics]);

  const stats = useMemo(() => {
    const safeNum = (val: unknown): number => {
      const n = Number(val);
      return Number.isFinite(n) && n >= 0 ? n : 0;
    };

    let totalReqs = 0;
    let totalErr4xx = 0;
    let totalErr5xx = 0;
    let totalLatency = 0;
    let maxLatency = 0;

    for (const m of Array.isArray(metrics) ? metrics : []) {
      totalReqs += safeNum(m?.request_count);
      totalErr4xx += safeNum(m?.error_4xx_count);
      totalErr5xx += safeNum(m?.error_5xx_count);
      totalLatency += safeNum(m?.total_latency_ms);
      maxLatency = Math.max(maxLatency, safeNum(m?.max_latency_ms));
    }

    const avgLatencyMs = totalReqs > 0 ? Math.round(totalLatency / totalReqs) : 0;
    const totalErrors = totalErr4xx + totalErr5xx;

    let health: FlowHealth = 'healthy';
    if (totalErr5xx > 0 || (totalReqs > 0 && totalErrors > Math.max(5, totalReqs * 0.05))) {
      health = 'error';
    } else if (avgLatencyMs >= 800 || maxLatency >= 3000) {
      health = 'elevated';
    }

    const nodesArr = Array.isArray(lineageData?.nodes) ? lineageData.nodes : [];
    const findNodeCount = (id: string) =>
      safeNum(nodesArr.find((n) => n?.id === id)?.row_count);

    return {
      totalReqs,
      totalErrors,
      totalErr5xx,
      avgLatencyMs,
      maxLatency,
      health,
      silverRows: findNodeCount('silver'),
      activeModels: findNodeCount('ml_models'),
      snapshots: findNodeCount('bi_snapshots'),
      telemetryCount: findNodeCount('telemetry'),
    };
  }, [lineageData, metrics]);

  const nodes: FlowNodeDef[] = useMemo(
    () => [
      {
        id: 'ui',
        title: 'React BI / Admin UI',
        subtitle: 'Vite + Lazy Chunks + Recharts',
        col: 1,
        row: 1,
        metric: `${stats.snapshots} BI Snapshots`,
        badge: 'ACTIVE',
        lane: 'request',
        icon: Monitor,
        description:
          'Renders lazy-loaded BI tabs, Growth Lab, and Admin User 360° Console with hover prefetching and client-side tenant-aware caching.',
        filesAndEndpoints: [
          'dashboard/src/App.tsx',
          'dashboard/src/services/api.ts',
          'dashboard/src/hooks/useTabTelemetry.ts',
        ],
        securityNote:
          'Session tokens stored client-side; logout clears analytics cache, sessionStorage, and fires keepalive sign-out.',
      },
      {
        id: 'auth_ctx',
        title: 'JWT + Tenant Context',
        subtitle: 'Argon2id + MFA + Workspace Scope',
        col: 2,
        row: 1,
        metric: 'HS256 + @app_tenant_id',
        badge: 'RLS',
        lane: 'request',
        icon: KeyRound,
        description:
          'Validates Bearer JWT, enforces role portals (ADMIN / OPERATOR / ANALYST / AUDITOR), and binds MySQL session tenant context.',
        filesAndEndpoints: [
          'POST /api/v1/auth/login',
          'POST /api/v1/auth/admin/login',
          'CALL sp_set_app_tenant_context(:tid)',
        ],
        securityNote:
          'Fail-closed DB Row-Level Security via fn_get_effective_tenant() prevents cross-tenant leakage on pooled connections.',
      },
      {
        id: 'middleware',
        title: 'FastAPI Middleware',
        subtitle: 'GZip + Quota + Hourly Metrics',
        col: 3,
        row: 1,
        metric:
          stats.totalReqs > 0
            ? `${stats.totalReqs.toLocaleString()} reqs • ${stats.avgLatencyMs}ms avg`
            : 'Waiting for traffic',
        badge:
          stats.health === 'error'
            ? `${stats.totalErrors} ERR`
            : stats.totalReqs > 0
            ? `${stats.maxLatency}ms MAX`
            : 'IDLE',
        lane: 'request',
        icon: Gauge,
        description:
          'Compresses payloads via GZipMiddleware, enforces workspace quotas, records hourly latency/error buckets, and emits Cache-Control headers.',
        filesAndEndpoints: [
          'backend/app/main.py',
          'GET /api/v1/admin/ops/api-metrics',
          'enforce_workspace_quota()',
        ],
        securityNote:
          'Sets Cache-Control: no-store, private on /api/v1/auth/* and /api/v1/admin/* responses.',
      },
      {
        id: 'rbac_cache',
        title: 'RBAC & Tenant Cache',
        subtitle: 'Server Guards + 2s/TTL Cache',
        col: 4,
        row: 1,
        metric: 'Zero Cross-Tenant Leaks',
        badge: 'GUARDED',
        lane: 'request',
        icon: ShieldCheck,
        description:
          'Enforces require_platform_owner / require_admin_access_actor and serves tenant-scoped cached responses with instant write invalidation.',
        filesAndEndpoints: [
          'backend/app/api/deps.py',
          'backend/app/core/cache.py',
          'invalidate_user360_overview_cache()',
        ],
        securityNote:
          'Admin endpoints require ROOT_ADMIN_EMAIL or non-expired admin_access_grants; telemetry writes invalidate overview cache immediately.',
      },
      {
        id: 'mysql_medallion',
        title: 'MySQL 8.4 Medallion',
        subtitle: 'Bronze -> Silver -> Gold Aggs',
        col: 5,
        row: 1,
        metric: `${stats.silverRows.toLocaleString()} Silver rows`,
        badge: '11.8–638ms',
        lane: 'storage',
        icon: Database,
        description:
          'Executes 11-field SHA-256 deduplication, quarantine isolation, and indexed gold_agg_* pre-aggregation tables switched via Migration 010b.',
        filesAndEndpoints: [
          'v_gold_* (10 baseline views)',
          'gold_agg_* pre-agg tables',
          'sp_stage_raw_transactions',
        ],
        securityNote:
          'Least-privilege fastapi_app@localhost holds SELECT/INSERT/UPDATE/EXECUTE only—no DDL or GRANT ALL.',
      },
      {
        id: 'ml_engine',
        title: 'ML & Agentic Engine',
        subtitle: 'scikit-learn + Gemini BI',
        col: 5,
        row: 2,
        metric: `${stats.activeModels} active models`,
        badge: 'READY',
        lane: 'storage',
        icon: Cpu,
        description:
          'Runs revenue forecasting, K-Means RFM, 30-day propensity (ROC-AUC 0.7442), Basket CF, and grounded Gemini BI reasoning.',
        filesAndEndpoints: [
          'GET /api/v1/ml/recommendations',
          'POST /api/v1/ml/purchase-prediction',
          'POST /api/v1/agent/ask',
        ],
        securityNote:
          'Model artifacts verified via SHA-256 checksums; AI queries audited and rate-limited per workspace.',
      },
      {
        id: 'telemetry_tables',
        title: 'Telemetry & Audit Store',
        subtitle: 'Sessions, Tabs, Actions, Metrics',
        col: 3,
        row: 2,
        metric: `${stats.telemetryCount.toLocaleString()} events`,
        badge: 'KEEPALIVE',
        lane: 'response',
        icon: Activity,
        description:
          'Receives 0ms non-blocking keepalive tab-open events, sign-in/out sessions, granular user actions, and hourly API metrics.',
        filesAndEndpoints: [
          'POST /api/v1/telemetry/tab-open',
          'user_auth_sessions / user_tab_activity_daily',
          'admin_api_request_metrics_hourly',
        ],
        securityNote:
          'User identity & tenant_id derived strictly from verified JWT claims (Pydantic extra="ignore" drops spoofed IDs).',
      },
      {
        id: 'ui_response',
        title: 'UI Charts, KPIs & 360°',
        subtitle: '3s Live Admin Sync + Growth Lab',
        col: 1,
        row: 2,
        metric: '3s Visibility Polling',
        badge: 'LIVE',
        lane: 'response',
        icon: Sparkles,
        description:
          'Hydrates Executive KPIs, Recharts sparklines, Growth Lab simulator, and Admin User 360° Command Center with stale-while-revalidate updates.',
        filesAndEndpoints: [
          'GET /api/v1/analytics/overview',
          'GET /api/v1/admin/user360/overview',
          'dashboard/src/components/admin/User360Console.tsx',
        ],
        securityNote:
          'Visibility-aware 3s polling pauses automatically in background tabs and guards against overlapping in-flight queries.',
      },
    ],
    [stats]
  );

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) || nodes[0],
    [nodes, selectedNodeId]
  );

  const durationSec = speed === 'fast' ? '1.2s' : '2.6s';
  const healthStroke =
    stats.health === 'error'
      ? '#EF4444'
      : stats.health === 'elevated'
      ? '#F59E0B'
      : '#10B981';
  const healthLabel =
    stats.health === 'error'
      ? 'Errors Detected'
      : stats.health === 'elevated'
      ? 'Elevated Latency'
      : 'Healthy Flow';

  return (
    <div className="space-y-4 min-w-0">
      <style>{`
        @keyframes flowDashForward {
          to { stroke-dashoffset: -36; }
        }
        @keyframes flowDashReverse {
          to { stroke-dashoffset: 36; }
        }
        .flow-line-forward {
          stroke-dasharray: 7 5;
          animation: flowDashForward var(--flow-speed, 2.6s) linear infinite;
        }
        .flow-line-paused {
          stroke-dasharray: 7 5;
          animation: none;
        }
      `}</style>

      {/* Controls & Legend Toolbar */}
      <div className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 min-w-0 overflow-hidden ${cardBg}`}>
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-cyan-500/15 text-cyan-500 flex items-center justify-center shrink-0">
            <Layers className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className={`text-sm font-bold truncate ${headText}`}>
                Live Frontend ↔ Backend Architecture Flow
              </h3>
              <span
                className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                  stats.health === 'error'
                    ? 'bg-rose-500/15 text-rose-500 border-rose-500/30'
                    : stats.health === 'elevated'
                    ? 'bg-amber-500/15 text-amber-500 border-amber-500/30'
                    : 'bg-emerald-500/15 text-emerald-500 border-emerald-500/30'
                }`}
              >
                <span
                  className="w-1.5 h-1.5 rounded-full animate-pulse"
                  style={{ backgroundColor: healthStroke }}
                />
                {healthLabel}
              </span>
            </div>
            <p className={`text-xs truncate ${mutedText}`}>
              Blue/Cyan = Request Path • Emerald/Violet = Response &amp; Async Keepalive Telemetry
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => {
              playSound('click');
              setIsPlaying((p) => !p);
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-semibold cursor-pointer ${subBg}`}
          >
            {isPlaying ? <Pause className="w-3.5 h-3.5 text-amber-500" /> : <Play className="w-3.5 h-3.5 text-emerald-500" />}
            <span>{isPlaying ? 'Pause' : 'Play'}</span>
          </button>

          <button
            type="button"
            onClick={() => {
              playSound('click');
              setSpeed((s) => (s === 'normal' ? 'fast' : 'normal'));
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-semibold cursor-pointer ${subBg}`}
            title="Toggle packet animation speed"
          >
            <Zap className={`w-3.5 h-3.5 ${speed === 'fast' ? 'text-cyan-500' : mutedText}`} />
            <span>Speed: {speed === 'fast' ? 'Fast' : 'Normal'}</span>
          </button>

          <button
            type="button"
            disabled={loading}
            onClick={() => {
              playSound('click');
              void loadMetrics();
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Sync</span>
          </button>
        </div>
      </div>

      {/* Animated SVG + Interactive Nodes Canvas */}
      <div
        className={`relative rounded-2xl border p-5 overflow-x-auto ${cardBg}`}
        style={{ ['--flow-speed' as string]: durationSec }}
      >
        <div className="relative min-w-[920px]">
          {/* Animated SVG Flow Layer */}
          <svg
            viewBox="0 0 1000 320"
            className="w-full h-[320px] block"
            preserveAspectRatio="xMidYMid meet"
            aria-label="Animated Frontend to Backend Data Flow"
          >
            <defs>
              <filter id="glowPacket" x="-50%" y="-50%" width="200%" height="200%">
                <feGaussianBlur stdDeviation="2.5" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            {/* Request Path: UI (95,75) -> Auth (295,75) -> Middleware (500,75) -> RBAC (705,75) -> MySQL (900,75) & ML (900,235) */}
            <path
              id="req-main"
              d="M 110 76 L 890 76"
              fill="none"
              stroke="#0EA5E9"
              strokeOpacity="0.45"
              strokeWidth="3"
              className={isPlaying ? 'flow-line-forward' : 'flow-line-paused'}
            />
            <path
              id="req-to-ml"
              d="M 705 92 C 770 140, 810 220, 885 235"
              fill="none"
              stroke="#38BDF8"
              strokeOpacity="0.45"
              strokeWidth="2.5"
              className={isPlaying ? 'flow-line-forward' : 'flow-line-paused'}
            />

            {/* Response Path: MySQL/Cache (890,115) -> FastAPI/RBAC -> Telemetry & UI Charts (110,235) */}
            <path
              id="resp-main"
              d="M 885 110 C 760 165, 620 205, 500 220 C 370 235, 240 235, 115 235"
              fill="none"
              stroke={healthStroke}
              strokeOpacity="0.55"
              strokeWidth="3"
              className={isPlaying ? 'flow-line-forward' : 'flow-line-paused'}
            />

            {/* Async Keepalive Telemetry Path: UI (110,115) -> Telemetry Tables (500,235) */}
            <path
              id="keepalive-path"
              d="M 130 112 C 210 175, 340 215, 485 235"
              fill="none"
              stroke="#8B5CF6"
              strokeOpacity="0.55"
              strokeWidth="2.5"
              className={isPlaying ? 'flow-line-forward' : 'flow-line-paused'}
            />

            {/* Animated Glowing Packets */}
            {isPlaying && (
              <>
                <circle r="5" fill="#38BDF8" filter="url(#glowPacket)">
                  <animateMotion dur={durationSec} repeatCount="indefinite" path="M 110 76 L 890 76" />
                </circle>
                <circle r="4.5" fill="#25B8BA" filter="url(#glowPacket)">
                  <animateMotion
                    dur={durationSec}
                    begin="0.6s"
                    repeatCount="indefinite"
                    path="M 705 92 C 770 140, 810 220, 885 235"
                  />
                </circle>
                <circle r="5" fill={healthStroke} filter="url(#glowPacket)">
                  <animateMotion
                    dur={durationSec}
                    begin="0.3s"
                    repeatCount="indefinite"
                    path="M 885 110 C 760 165, 620 205, 500 220 C 370 235, 240 235, 115 235"
                  />
                </circle>
                <circle r="4.5" fill="#A78BFA" filter="url(#glowPacket)">
                  <animateMotion
                    dur={durationSec}
                    begin="0.9s"
                    repeatCount="indefinite"
                    path="M 130 112 C 210 175, 340 215, 485 235"
                  />
                </circle>
              </>
            )}

            {/* Path Labels */}
            <text x="500" y="28" textAnchor="middle" fill={darkTheme ? '#7DD3FC' : '#0284C7'} fontSize="11" fontWeight="700">
              REQUEST PATH: React UI → JWT + Tenant Context → FastAPI Middleware → RBAC &amp; Cache → MySQL 8.4 / ML Engine
            </text>
            <text x="310" y="182" textAnchor="middle" fill="#8B5CF6" fontSize="10" fontWeight="700">
              async keepalive (0ms)
            </text>
            <text x="500" y="304" textAnchor="middle" fill={healthStroke} fontSize="11" fontWeight="700">
              RESPONSE &amp; TELEMETRY PATH: Gold Views / Cached JSON → FastAPI Response → Charts, KPIs &amp; Telemetry Tables
            </text>
          </svg>

          {/* Interactive Node Overlay Grid aligned to SVG coordinates */}
          <div className="pointer-events-none absolute inset-0 grid grid-cols-5 grid-rows-2 gap-3 px-2 py-9 items-center">
            {nodes.map((n) => {
              const Icon = n.icon;
              const isSelected = selectedNode.id === n.id;
              const colClass =
                n.col === 1
                  ? 'col-start-1'
                  : n.col === 2
                  ? 'col-start-2'
                  : n.col === 3
                  ? 'col-start-3'
                  : n.col === 4
                  ? 'col-start-4'
                  : 'col-start-5';
              const rowClass = n.row === 1 ? 'row-start-1' : 'row-start-2';
              const laneRing =
                n.lane === 'request'
                  ? 'border-sky-500/40'
                  : n.lane === 'response'
                  ? 'border-emerald-500/40'
                  : 'border-indigo-500/40';

              return (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => {
                    playSound('click');
                    setSelectedNodeId(n.id);
                  }}
                  className={`pointer-events-auto text-left rounded-xl border p-2.5 shadow-sm transition-all cursor-pointer min-w-0 ${colClass} ${rowClass} ${
                    isSelected
                      ? darkTheme
                        ? 'bg-slate-800 border-blue-400 ring-2 ring-blue-500/30'
                        : 'bg-blue-50 border-[#2855B8] ring-2 ring-[#2855B8]/25'
                      : `${darkTheme ? 'bg-slate-900/95' : 'bg-white/95'} ${laneRing} hover:border-blue-400`
                  }`}
                >
                  <div className="flex items-center justify-between gap-1.5 min-w-0">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <Icon className="w-3.5 h-3.5 text-[#2855B8] dark:text-sky-400 shrink-0" />
                      <span className={`text-[11px] font-bold truncate ${headText}`}>{n.title}</span>
                    </div>
                    <span className="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-blue-500/15 text-[#2855B8] dark:text-sky-300 shrink-0">
                      {n.badge}
                    </span>
                  </div>
                  <div className={`text-[10px] truncate mt-0.5 ${mutedText}`}>{n.subtitle}</div>
                  <div className={`text-[11px] font-mono font-semibold tabular-nums truncate mt-1 ${headText}`}>
                    {n.metric}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Inline Selected Node Detail Strip */}
      <div className={`rounded-2xl border p-4 min-w-0 overflow-hidden ${cardBg}`}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1 max-w-2xl min-w-0">
            <div className="flex items-center gap-2">
              <Server className="w-4 h-4 text-[#2855B8] shrink-0" />
              <span className={`text-sm font-bold ${headText}`}>{selectedNode.title}</span>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-blue-500/15 text-[#2855B8] dark:text-sky-300">
                {selectedNode.badge}
              </span>
            </div>
            <p className={`text-xs leading-relaxed ${mutedText}`}>{selectedNode.description}</p>
          </div>
          <div className="text-right shrink-0">
            <div className={`text-[10px] font-semibold uppercase ${mutedText}`}>Live Telemetry</div>
            <div className={`text-sm font-bold font-mono tabular-nums ${headText}`}>{selectedNode.metric}</div>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-3 pt-3 border-t border-slate-700/20">
          <div className="min-w-0">
            <div className={`text-[10px] font-bold uppercase tracking-wider mb-1 ${mutedText}`}>
              Powered By
            </div>
            <div className="flex flex-wrap gap-1.5">
              {selectedNode.filesAndEndpoints.map((item) => (
                <code key={item} className={`px-2 py-0.5 rounded text-[11px] font-mono border truncate max-w-full ${subBg}`}>
                  {item}
                </code>
              ))}
            </div>
          </div>
          <div className="min-w-0">
            <div className={`text-[10px] font-bold uppercase tracking-wider mb-1 ${mutedText}`}>
              Security &amp; Isolation Guarantee
            </div>
            <p className={`text-xs ${mutedText}`}>{selectedNode.securityNote}</p>
          </div>
        </div>
      </div>
    </div>
  );
};
