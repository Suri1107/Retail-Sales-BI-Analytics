import React, { Component, ErrorInfo, ReactNode, Suspense, lazy, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  FileCheck2,
  FileText,
  GitBranch,
  HardDrive,
  Layers,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import {
  adminOpsApi,
  DataLineageResponse,
  LineageEdge,
  LineageNode,
} from '../../api/adminUser360';
import { useSound } from '../../context/SoundContext';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';

const LiveArchitectureFlow = lazy(() =>
  import('./LiveArchitectureFlow').then((m) => ({ default: m.LiveArchitectureFlow }))
);

interface DataLineageTabProps {
  darkTheme: boolean;
}

interface SvgConnector {
  id: string;
  source: string;
  target: string;
  label: string;
  d: string;
  midX: number;
  midY: number;
}

const COLUMN_HEADERS = [
  { col: 1, title: '1. Sources & Telemetry' },
  { col: 2, title: '2. Validation & Silver' },
  { col: 3, title: '3. Analytical Gold Layer' },
  { col: 4, title: '4. Serving & Lakehouse' },
];

const NODE_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  sources: Database,
  telemetry: Activity,
  contracts: FileCheck2,
  silver: Layers,
  quarantine: ShieldAlert,
  gold: Sparkles,
  bi_snapshots: FileText,
  ml_models: Cpu,
  lakehouse: HardDrive,
};

class LineageErrorBoundary extends Component<
  { children: ReactNode; darkTheme: boolean; onRetry: () => void },
  { hasError: boolean }
> {
  public state = { hasError: false };
  public static getDerivedStateFromError() {
    return { hasError: true };
  }
  public componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('DataLineage render error:', error.message, info.componentStack);
  }
  public render() {
    if (this.state.hasError) {
      return (
        <div
          className={`rounded-2xl border p-6 text-center space-y-3 ${
            this.props.darkTheme ? 'bg-slate-900 border-slate-800 text-slate-200' : 'bg-white border-[#E5E9F2] text-slate-700'
          }`}
        >
          <AlertTriangle className="w-6 h-6 text-amber-500 mx-auto" />
          <div className="text-xs font-semibold">Unable to render lineage diagram for the current payload.</div>
          <button
            type="button"
            onClick={() => {
              this.setState({ hasError: false });
              this.props.onRetry();
            }}
            className="px-3 py-1.5 rounded-lg bg-[#2855B8] text-white text-xs font-semibold cursor-pointer"
          >
            Retry
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

export const DataLineageTab: React.FC<DataLineageTabProps> = ({ darkTheme }) => {
  const { playSound } = useSound();
  const [data, setData] = useState<DataLineageResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string>('gold');
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [connectors, setConnectors] = useState<SvgConnector[]>([]);
  const [viewMode, setViewMode] = useState<'medallion' | 'live-flow'>('medallion');

  const graphRef = useRef<HTMLDivElement | null>(null);
  const nodeRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const loadLineage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminOpsApi.getDataLineage();
      setData(res);
      if (res.nodes.length > 0 && !res.nodes.some((n) => n.id === selectedNodeId)) {
        setSelectedNodeId(res.nodes[0].id);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load live data lineage.');
    } finally {
      setLoading(false);
    }
  }, [selectedNodeId]);

  useEffect(() => {
    void loadLineage();
  }, [loadLineage]);

  const computeConnectors = useCallback(() => {
    const container = graphRef.current;
    if (!container || !data) {
      setConnectors([]);
      return;
    }
    const cRect = container.getBoundingClientRect();
    const next: SvgConnector[] = [];

    data.edges.forEach((edge: LineageEdge) => {
      const srcEl = nodeRefs.current[edge.source];
      const tgtEl = nodeRefs.current[edge.target];
      if (!srcEl || !tgtEl) return;

      const sRect = srcEl.getBoundingClientRect();
      const tRect = tgtEl.getBoundingClientRect();

      const x1 = sRect.right - cRect.left;
      const y1 = sRect.top + sRect.height / 2 - cRect.top;
      const x2 = tRect.left - cRect.left;
      const y2 = tRect.top + tRect.height / 2 - cRect.top;

      if (x2 <= x1 + 8) return; // Skip horizontal bezier when stacked vertically on narrow screens

      const dx = Math.max(32, (x2 - x1) * 0.45);
      const d = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
      next.push({
        id: `${edge.source}->${edge.target}`,
        source: edge.source,
        target: edge.target,
        label: edge.label,
        d,
        midX: (x1 + x2) / 2,
        midY: (y1 + y2) / 2,
      });
    });

    setConnectors(next);
  }, [data]);

  useLayoutEffect(() => {
    computeConnectors();
    const container = graphRef.current;
    if (!container) return;
    const ro = new ResizeObserver(() => computeConnectors());
    ro.observe(container);
    window.addEventListener('resize', computeConnectors);
    return () => {
      ro.disconnect();
      window.removeEventListener('resize', computeConnectors);
    };
  }, [computeConnectors]);

  const nodesByColumn = useMemo(() => {
    const map: Record<number, LineageNode[]> = { 1: [], 2: [], 3: [], 4: [] };
    (data?.nodes || []).forEach((node) => {
      const col = node.column >= 1 && node.column <= 4 ? node.column : 1;
      map[col].push(node);
    });
    return map;
  }, [data]);

  const selectedNode = useMemo(
    () => (data?.nodes || []).find((n) => n.id === selectedNodeId) || null,
    [data, selectedNodeId]
  );

  const activeFocusId = hoveredNodeId || selectedNodeId;

  const badgeStyle = (status: string) => {
    if (status === 'WARNING') {
      return 'bg-amber-500/15 text-amber-500 border-amber-500/30';
    }
    if (status === 'READY') {
      return 'bg-sky-500/15 text-sky-400 border-sky-500/30';
    }
    return 'bg-emerald-500/15 text-emerald-500 border-emerald-500/30';
  };

  if (loading && !data) return <LoadingSkeleton rows={6} />;
  if (error && !data) return <ErrorState message={error} onRetry={loadLineage} />;

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <div className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 ${cardBg}`}>
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-blue-500/15 text-blue-500 flex items-center justify-center">
            <GitBranch className="w-4 h-4" />
          </div>
          <div>
            <h3 className={`text-sm font-bold ${headText}`}>End-to-End Medallion & Lakehouse Lineage</h3>
            <p className={`text-xs ${mutedText}`}>
              Live row counts and health across Bronze, Contracts, Silver, Quarantine, Gold Pre-Aggs, BI, ML & Parquet
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <div className={`inline-flex items-center p-1 rounded-xl border ${subBg}`}>
            <button
              type="button"
              onClick={() => {
                playSound('click');
                setViewMode('medallion');
              }}
              className={`px-3 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                viewMode === 'medallion'
                  ? 'bg-[#2855B8] text-white shadow-xs'
                  : mutedText
              }`}
            >
              Medallion Lineage
            </button>
            <button
              type="button"
              onClick={() => {
                playSound('click');
                setViewMode('live-flow');
              }}
              className={`px-3 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                viewMode === 'live-flow'
                  ? 'bg-[#2855B8] text-white shadow-xs'
                  : mutedText
              }`}
            >
              Live Request Flow
            </button>
          </div>
          {data?.generated_at && (
            <span className={`text-[11px] font-mono ${mutedText}`}>
              Snapshot: {new Date(data.generated_at).toLocaleTimeString()}
            </span>
          )}
          <button
            onClick={() => {
              playSound('click');
              void loadLineage();
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh Counts</span>
          </button>
        </div>
      </div>

      {viewMode === 'live-flow' ? (
        <LineageErrorBoundary darkTheme={darkTheme} onRetry={loadLineage}>
          <Suspense fallback={<LoadingSkeleton rows={6} />}>
            <LiveArchitectureFlow darkTheme={darkTheme} lineageData={data} />
          </Suspense>
        </LineageErrorBoundary>
      ) : (
        <LineageErrorBoundary darkTheme={darkTheme} onRetry={loadLineage}>

      {/* 4-Column Interactive DAG */}
      <div ref={graphRef} className={`relative rounded-2xl border p-5 overflow-x-auto ${cardBg}`}>
        {/* SVG Bezier Connectors */}
        <svg
          className="pointer-events-none absolute inset-0 w-full h-full hidden lg:block"
          aria-hidden="true"
        >
          <defs>
            <marker
              id="lineage-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill={darkTheme ? '#60A5FA' : '#2855B8'} />
            </marker>
            <marker
              id="lineage-arrow-muted"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="5"
              markerHeight="5"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill={darkTheme ? '#475569' : '#CBD5E1'} />
            </marker>
          </defs>
          {connectors.map((c) => {
            const isHighlighted =
              activeFocusId === c.source || activeFocusId === c.target;
            return (
              <g key={c.id}>
                <path
                  d={c.d}
                  fill="none"
                  stroke={
                    isHighlighted
                      ? darkTheme
                        ? '#60A5FA'
                        : '#2855B8'
                      : darkTheme
                      ? '#334155'
                      : '#CBD5E1'
                  }
                  strokeWidth={isHighlighted ? 2.2 : 1.4}
                  strokeDasharray={isHighlighted ? undefined : '4 3'}
                  markerEnd={isHighlighted ? 'url(#lineage-arrow)' : 'url(#lineage-arrow-muted)'}
                />
              </g>
            );
          })}
        </svg>

        <div className="relative z-10 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-8 min-w-[760px]">
          {COLUMN_HEADERS.map((colDef) => (
            <div key={colDef.col} className="flex flex-col gap-4">
              <div className={`text-[11px] font-bold uppercase tracking-wider px-1 ${mutedText}`}>
                {colDef.title}
              </div>
              <div className="flex flex-col gap-4 justify-center flex-1">
                {(nodesByColumn[colDef.col] || []).map((node) => {
                  const Icon = NODE_ICONS[node.id] || Database;
                  const isSelected = selectedNodeId === node.id;
                  return (
                    <motion.button
                      key={node.id}
                      ref={(el) => {
                        nodeRefs.current[node.id] = el;
                      }}
                      type="button"
                      whileHover={{ y: -2 }}
                      whileTap={{ scale: 0.99 }}
                      onMouseEnter={() => setHoveredNodeId(node.id)}
                      onMouseLeave={() => setHoveredNodeId(null)}
                      onClick={() => {
                        playSound('click');
                        setSelectedNodeId(node.id);
                      }}
                      className={`text-left rounded-xl border p-3.5 transition-all cursor-pointer ${
                        isSelected
                          ? darkTheme
                            ? 'bg-slate-800 border-blue-500 ring-2 ring-blue-500/30'
                            : 'bg-blue-50/70 border-[#2855B8] ring-2 ring-[#2855B8]/20'
                          : subBg
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2 mb-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <div className="w-7 h-7 rounded-lg bg-blue-500/15 text-blue-500 flex items-center justify-center shrink-0">
                            <Icon className="w-3.5 h-3.5" />
                          </div>
                          <span className={`text-xs font-bold truncate ${headText}`}>{node.title}</span>
                        </div>
                        <span
                          className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[9px] font-bold border shrink-0 ${badgeStyle(
                            node.status
                          )}`}
                        >
                          {node.status === 'WARNING' ? (
                            <AlertTriangle className="w-2.5 h-2.5" />
                          ) : (
                            <CheckCircle2 className="w-2.5 h-2.5" />
                          )}
                          {node.status}
                        </span>
                      </div>
                      <div className={`text-sm font-extrabold font-mono ${headText}`}>
                        {node.metric_label}
                      </div>
                      {node.secondary_metric && (
                        <div className={`text-[11px] mt-0.5 truncate ${mutedText}`}>
                          {node.secondary_metric}
                        </div>
                      )}
                    </motion.button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Selected Node Inspector */}
      {selectedNode && (
        <div className={`rounded-2xl border p-5 ${cardBg}`}>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1 max-w-2xl">
              <div className="flex items-center gap-2">
                <span className={`text-base font-bold ${headText}`}>{selectedNode.title}</span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${badgeStyle(
                    selectedNode.status
                  )}`}
                >
                  {selectedNode.status}
                </span>
              </div>
              <p className={`text-xs leading-relaxed ${mutedText}`}>{selectedNode.description}</p>
            </div>
            <div className="text-right">
              <div className={`text-xs uppercase font-semibold ${mutedText}`}>Live Metric</div>
              <div className={`text-lg font-extrabold font-mono ${headText}`}>
                {selectedNode.metric_label}
              </div>
              {selectedNode.row_count !== null && (
                <div className={`text-[11px] font-mono ${mutedText}`}>
                  Count: {selectedNode.row_count.toLocaleString()}
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4 pt-4 border-t border-slate-700/30">
            <div>
              <div className={`text-[11px] font-bold uppercase tracking-wider mb-1.5 ${mutedText}`}>
                Tables, Views & Modules
              </div>
              <div className="flex flex-wrap gap-1.5">
                {selectedNode.tables_views.map((tv) => (
                  <code
                    key={tv}
                    className={`px-2 py-1 rounded-lg text-[11px] font-mono border ${subBg}`}
                  >
                    {tv}
                  </code>
                ))}
              </div>
            </div>
            <div>
              <div className={`text-[11px] font-bold uppercase tracking-wider mb-1.5 ${mutedText}`}>
                Architecture Decision Record
              </div>
              {selectedNode.adr_ref ? (
                <div className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs font-mono ${subBg}`}>
                  <FileText className="w-3.5 h-3.5 text-blue-500" />
                  <span>docs/adr/{selectedNode.adr_ref}</span>
                </div>
              ) : (
                <span className={`text-xs ${mutedText}`}>No linked ADR</span>
              )}
            </div>
          </div>
        </div>
      )}
        </LineageErrorBoundary>
      )}
    </div>
  );
};
