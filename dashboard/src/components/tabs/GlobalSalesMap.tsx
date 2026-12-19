import React, { useMemo, useRef, useState } from 'react';
import { geoNaturalEarth1, geoPath } from 'd3-geo';
import { feature } from 'topojson-client';
import type { Topology, GeometryCollection } from 'topojson-specification';
import worldAtlas from 'world-atlas/countries-110m.json';
import { motion, useReducedMotion } from 'framer-motion';
import {
  AlertCircle,
  Compass,
  Globe,
  Maximize2,
  Minimize2,
  RotateCcw,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { CountryPerformanceMetric } from '../../types';
import { useCurrency } from '../../context/CurrencyContext';
import {
  CONTINENT_PRESETS,
  ContinentPreset,
  normalizeCountryName,
} from '../../utils/countryIsoMap';
import { AnimatedCard } from '../common/MotionPrimitives';

type MapMetricKey = 'revenue' | 'orders' | 'customers' | 'refunds' | 'units';

interface GlobalSalesMapProps {
  countries: CountryPerformanceMetric[];
}

interface CountryFeature {
  type: 'Feature';
  id?: string | number;
  properties: { name?: string };
  geometry: any;
}

const METRIC_OPTIONS: Array<{ key: MapMetricKey; label: string }> = [
  { key: 'revenue', label: 'Revenue' },
  { key: 'orders', label: 'Orders' },
  { key: 'customers', label: 'Customers' },
  { key: 'refunds', label: 'Refunds' },
  { key: 'units', label: 'Units Sold' },
];

const BLUE_SCALE = ['#DBEAFE', '#93C5FD', '#3B82F6', '#1D4ED8', '#1E3A8A'];
const NEGATIVE_COLOR = '#E11D48';
const MISSING_COLOR = '#E2E8F0';

const SVG_WIDTH = 960;
const SVG_HEIGHT = 480;

function getMetricValue(m: CountryPerformanceMetric, key: MapMetricKey): number {
  switch (key) {
    case 'revenue':
      return m.net_revenue;
    case 'orders':
      return m.total_orders;
    case 'customers':
      return m.total_customers;
    case 'refunds':
      return m.refund_value;
    case 'units':
      return m.total_units_sold;
  }
}

export const GlobalSalesMap: React.FC<GlobalSalesMapProps> = ({ countries }) => {
  const { formatCurrency, formatCompactCurrency } = useCurrency();
  const shouldReduceMotion = useReducedMotion();
  const containerRef = useRef<HTMLDivElement | null>(null);

  const [metric, setMetric] = useState<MapMetricKey>('revenue');
  const [continent, setContinent] = useState<ContinentPreset['id']>('WORLD');
  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const dragStartRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const [isFullscreen, setIsFullscreen] = useState<boolean>(false);

  const [hovered, setHovered] = useState<{
    name: string;
    metricData: CountryPerformanceMetric | null;
    x: number;
    y: number;
  } | null>(null);
  const [selectedCountry, setSelectedCountry] = useState<{
    name: string;
    isoNumeric: string;
    metricData: CountryPerformanceMetric | null;
  } | null>(null);
  const [showUnmatched, setShowUnmatched] = useState<boolean>(false);

  // Build static GeoJSON features & SVG path generator once from locally bundled TopoJSON
  const { features, pathGen, projection, featureByIso } = useMemo(() => {
    const topology = worldAtlas as unknown as Topology<{
      countries: GeometryCollection<{ name?: string }>;
    }>;
    const fc = feature(topology, topology.objects.countries) as unknown as {
      features: CountryFeature[];
    };
    const proj = geoNaturalEarth1().fitExtent(
      [
        [16, 16],
        [SVG_WIDTH - 16, SVG_HEIGHT - 16],
      ],
      fc as any
    );
    const pg = geoPath(proj);
    const byIso = new Map<string, CountryFeature>();
    for (const f of fc.features) {
      if (f.id !== undefined && f.id !== null) {
        byIso.set(String(f.id).padStart(3, '0'), f);
      }
    }
    return { features: fc.features, pathGen: pg, projection: proj, featureByIso: byIso };
  }, []);

  // Normalize dataset rows via ISO numeric codes and track unmatched locations
  const { byIsoMetrics, unmatchedLocations, maxPositive, minPositive, hasNegative, totalGlobalRevenue } =
    useMemo(() => {
      const map = new Map<string, CountryPerformanceMetric>();
      const unmatched: Array<{ rawCountry: string; isoAlpha3: string | null; metric: CountryPerformanceMetric }> = [];
      let totalRev = 0;

      for (const row of countries) {
        totalRev += row.net_revenue;
        const norm = normalizeCountryName(row.country);
        if (norm.isoNumeric && featureByIso.has(norm.isoNumeric)) {
          const existing = map.get(norm.isoNumeric);
          if (existing) {
            map.set(norm.isoNumeric, {
              ...existing,
              total_orders: existing.total_orders + row.total_orders,
              total_customers: existing.total_customers + row.total_customers,
              total_units_sold: existing.total_units_sold + row.total_units_sold,
              gross_revenue: existing.gross_revenue + row.gross_revenue,
              refund_value: existing.refund_value + row.refund_value,
              net_revenue: existing.net_revenue + row.net_revenue,
              average_order_value:
                existing.total_orders + row.total_orders > 0
                  ? (existing.net_revenue + row.net_revenue) / (existing.total_orders + row.total_orders)
                  : 0,
            });
          } else {
            map.set(norm.isoNumeric, { ...row, country: norm.canonicalName });
          }
        } else {
          unmatched.push({
            rawCountry: row.country,
            isoAlpha3: norm.isoAlpha3,
            metric: row,
          });
        }
      }

      let maxP = 0;
      let minP = Infinity;
      let negFound = false;
      for (const m of map.values()) {
        const val = getMetricValue(m, metric);
        if (val < 0) {
          negFound = true;
        } else if (val > 0) {
          if (val > maxP) maxP = val;
          if (val < minP) minP = val;
        }
      }
      if (minP === Infinity) minP = 0;

      return {
        byIsoMetrics: map,
        unmatchedLocations: unmatched,
        maxPositive: maxP,
        minPositive: minP,
        hasNegative: negFound,
        totalGlobalRevenue: totalRev,
      };
    }, [countries, featureByIso, metric]);

  const getFillColor = (m: CountryPerformanceMetric | undefined): string => {
    if (!m) return MISSING_COLOR;
    const val = getMetricValue(m, metric);
    if (val < 0) return NEGATIVE_COLOR;
    if (val === 0 || maxPositive <= 0) return BLUE_SCALE[0];
    // Log-compressed ratio keeps secondary markets clearly visible alongside top market
    const logVal = Math.log1p(val);
    const logMax = Math.log1p(maxPositive);
    const ratio = logMax > 0 ? Math.min(1, Math.max(0, logVal / logMax)) : 0;
    const idx = Math.min(BLUE_SCALE.length - 1, Math.floor(ratio * (BLUE_SCALE.length - 0.01)));
    return BLUE_SCALE[idx];
  };

  const formatMetricVal = (val: number): string => {
    if (metric === 'revenue' || metric === 'refunds') {
      return formatCompactCurrency(val);
    }
    return Math.round(val).toLocaleString();
  };

  const applyContinentPreset = (presetId: ContinentPreset['id']) => {
    setContinent(presetId);
    const preset = CONTINENT_PRESETS.find((p) => p.id === presetId);
    if (!preset || preset.id === 'WORLD') {
      setZoom(1);
      setPan({ x: 0, y: 0 });
      return;
    }
    const pt = projection(preset.lonLat);
    if (pt) {
      const z = preset.zoom;
      setZoom(z);
      setPan({
        x: SVG_WIDTH / 2 - pt[0] * z,
        y: SVG_HEIGHT / 2 - pt[1] * z,
      });
    }
  };

  const handleReset = () => {
    setContinent('WORLD');
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setSelectedCountry(null);
  };

  const handleZoomStep = (factor: number) => {
    setZoom((prev) => {
      const next = Math.min(8, Math.max(1, Number((prev * factor).toFixed(2))));
      if (next === 1) {
        setPan({ x: 0, y: 0 });
        setContinent('WORLD');
      } else {
        const scaleRatio = next / prev;
        setPan((p) => ({
          x: SVG_WIDTH / 2 - (SVG_WIDTH / 2 - p.x) * scaleRatio,
          y: SVG_HEIGHT / 2 - (SVG_HEIGHT / 2 - p.y) * scaleRatio,
        }));
      }
      return next;
    });
  };

  const toggleFullscreen = () => {
    if (!isFullscreen) {
      if (containerRef.current?.requestFullscreen) {
        containerRef.current.requestFullscreen().catch(() => {});
      }
      setIsFullscreen(true);
    } else {
      if (document.fullscreenElement) {
        document.exitFullscreen().catch(() => {});
      }
      setIsFullscreen(false);
    }
  };

  return (
    <div
      ref={containerRef}
      className={isFullscreen ? 'bg-white p-4 fixed inset-0 z-50 overflow-auto flex flex-col' : ''}
    >
      <AnimatedCard hoverEffect={false} className="p-5 bg-white flex-1 flex flex-col">
        {/* Map Header & Controls */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 tracking-tight flex items-center gap-2">
              <Globe className="w-4 h-4 text-[#2855B8]" />
              Interactive Global Sales Map
              <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-[#2855B8] border border-blue-100">
                7 Continents · ISO-3166
              </span>
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Hover territories for live metrics or click any country for detailed breakdown
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Metric Switcher */}
            <div className="inline-flex bg-[#F8FAFC] p-1 rounded-lg border border-[#E2E8F0]">
              {METRIC_OPTIONS.map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => setMetric(opt.key)}
                  className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-colors ${
                    metric === opt.key
                      ? 'bg-[#2855B8] text-white shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {/* Continent Preset Selector */}
            <div className="flex items-center gap-1.5 bg-[#F8FAFC] px-2.5 py-1 rounded-lg border border-[#E2E8F0]">
              <Compass className="w-3.5 h-3.5 text-slate-500" />
              <select
                aria-label="Select continent view"
                value={continent}
                onChange={(e) => applyContinentPreset(e.target.value as ContinentPreset['id'])}
                className="bg-transparent text-xs font-semibold text-slate-700 focus:outline-none cursor-pointer"
              >
                {CONTINENT_PRESETS.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Zoom / Reset / Fullscreen */}
            <div className="inline-flex items-center gap-1 bg-[#F8FAFC] p-1 rounded-lg border border-[#E2E8F0]">
              <button
                type="button"
                title="Zoom in"
                onClick={() => handleZoomStep(1.4)}
                className="p-1.5 rounded hover:bg-white text-slate-600 hover:text-slate-900 transition-colors"
              >
                <ZoomIn className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                title="Zoom out"
                onClick={() => handleZoomStep(1 / 1.4)}
                className="p-1.5 rounded hover:bg-white text-slate-600 hover:text-slate-900 transition-colors"
              >
                <ZoomOut className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                title="Reset to World view"
                onClick={handleReset}
                className="p-1.5 rounded hover:bg-white text-slate-600 hover:text-slate-900 transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                title={isFullscreen ? 'Exit fullscreen' : 'Fullscreen'}
                onClick={toggleFullscreen}
                className="p-1.5 rounded hover:bg-white text-slate-600 hover:text-slate-900 transition-colors"
              >
                {isFullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
              </button>
            </div>
          </div>
        </div>

        {/* Map Canvas */}
        <motion.div
          initial={shouldReduceMotion ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4 }}
          className={`relative w-full rounded-xl border border-[#E2E8F0] bg-gradient-to-b from-slate-50 to-blue-50/30 overflow-hidden select-none ${
            isFullscreen ? 'flex-1 min-h-[480px]' : 'h-[430px] sm:h-[490px]'
          } ${isDragging ? 'cursor-grabbing' : 'cursor-grab'}`}
          onMouseDown={(e) => {
            setIsDragging(true);
            dragStartRef.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
          }}
          onMouseMove={(e) => {
            if (!isDragging || !dragStartRef.current || !containerRef.current) return;
            const rect = containerRef.current.getBoundingClientRect();
            const scaleX = SVG_WIDTH / Math.max(1, rect.width);
            const dx = (e.clientX - dragStartRef.current.x) * scaleX;
            const dy = (e.clientY - dragStartRef.current.y) * scaleX;
            setPan({
              x: dragStartRef.current.panX + dx,
              y: dragStartRef.current.panY + dy,
            });
          }}
          onMouseUp={() => {
            setIsDragging(false);
            dragStartRef.current = null;
          }}
          onMouseLeave={() => {
            setIsDragging(false);
            dragStartRef.current = null;
            setHovered(null);
          }}
          onWheel={(e) => {
            if (e.ctrlKey || zoom > 1) {
              e.preventDefault();
              handleZoomStep(e.deltaY < 0 ? 1.15 : 1 / 1.15);
            }
          }}
        >
          <svg
            viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
            className="w-full h-full"
            role="img"
            aria-label="Global sales choropleth map across seven continents"
          >
            <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
              {features.map((feat, idx) => {
                const isoId = feat.id !== undefined ? String(feat.id).padStart(3, '0') : `idx-${idx}`;
                const m = byIsoMetrics.get(isoId);
                const d = pathGen(feat as any) || '';
                const isSelected = selectedCountry?.isoNumeric === isoId;
                const fill = getFillColor(m);
                const labelName = m?.country || feat.properties?.name || `Territory ${isoId}`;

                return (
                  <path
                    key={isoId}
                    d={d}
                    fill={fill}
                    stroke={isSelected ? '#0F172A' : '#FFFFFF'}
                    strokeWidth={isSelected ? 1.4 / zoom : 0.55 / zoom}
                    className="transition-colors duration-200 hover:brightness-95 cursor-pointer"
                    onMouseMove={(e) => {
                      const box = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
                      setHovered({
                        name: labelName,
                        metricData: m || null,
                        x: e.clientX - box.left,
                        y: e.clientY - box.top,
                      });
                    }}
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedCountry({
                        name: labelName,
                        isoNumeric: isoId,
                        metricData: m || null,
                      });
                    }}
                  />
                );
              })}
            </g>
          </svg>

          {/* Hover Tooltip */}
          {hovered && (
            <div
              className="pointer-events-none absolute z-20 bg-slate-900/95 text-white rounded-xl px-3.5 py-2.5 shadow-xl border border-slate-700/80 text-xs min-w-[210px]"
              style={{
                left: Math.min(hovered.x + 14, 700),
                top: Math.max(8, hovered.y - 10),
              }}
            >
              <div className="font-bold text-sm text-white mb-1.5 flex items-center justify-between gap-2">
                <span>{hovered.name}</span>
                {hovered.metricData ? (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-500/20 text-blue-200 font-mono">
                    Active
                  </span>
                ) : (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-700 text-slate-300 font-mono">
                    No Data
                  </span>
                )}
              </div>
              {hovered.metricData ? (
                <div className="space-y-1 text-[11px]">
                  <div className="flex justify-between gap-4">
                    <span className="text-slate-300">Net Revenue:</span>
                    <span className="font-mono font-bold text-blue-300">
                      {formatCurrency(hovered.metricData.net_revenue)}
                    </span>
                  </div>
                  <div className="flex justify-between gap-4">
                    <span className="text-slate-300">Orders:</span>
                    <span className="font-mono">{hovered.metricData.total_orders.toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between gap-4">
                    <span className="text-slate-300">Customers:</span>
                    <span className="font-mono">{hovered.metricData.total_customers.toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between gap-4">
                    <span className="text-slate-300">Units Sold:</span>
                    <span className="font-mono">{hovered.metricData.total_units_sold.toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between gap-4">
                    <span className="text-slate-300">Refunds:</span>
                    <span className="font-mono text-rose-300">
                      {hovered.metricData.refund_value > 0
                        ? `-${formatCurrency(hovered.metricData.refund_value)}`
                        : formatCurrency(0)}
                    </span>
                  </div>
                </div>
              ) : (
                <p className="text-[11px] text-slate-300">No recorded transactions in active dataset.</p>
              )}
            </div>
          )}

          {/* Selected Country Detail Drawer */}
          {selectedCountry && (
            <div className="absolute bottom-3 right-3 z-20 w-72 bg-white/95 backdrop-blur border border-[#E2E8F0] rounded-xl shadow-xl p-4 text-xs">
              <div className="flex items-start justify-between gap-2 mb-2">
                <div>
                  <h4 className="font-bold text-slate-900 text-sm">{selectedCountry.name}</h4>
                  <span className="text-[10px] font-mono text-slate-500">
                    ISO-3166 Numeric #{selectedCountry.isoNumeric}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedCountry(null)}
                  className="p-1 rounded hover:bg-slate-100 text-slate-500"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
              {selectedCountry.metricData ? (
                <div className="space-y-1.5 pt-2 border-t border-slate-100">
                  <div className="flex justify-between">
                    <span className="text-slate-500">Net Revenue</span>
                    <span className="font-mono font-bold text-[#2855B8]">
                      {formatCurrency(selectedCountry.metricData.net_revenue)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Global Share</span>
                    <span className="font-mono font-semibold text-slate-800">
                      {totalGlobalRevenue > 0
                        ? `${((selectedCountry.metricData.net_revenue / totalGlobalRevenue) * 100).toFixed(2)}%`
                        : '0.00%'}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Orders / Customers</span>
                    <span className="font-mono text-slate-800">
                      {selectedCountry.metricData.total_orders.toLocaleString()} /{' '}
                      {selectedCountry.metricData.total_customers.toLocaleString()}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Units Sold</span>
                    <span className="font-mono text-slate-800">
                      {selectedCountry.metricData.total_units_sold.toLocaleString()}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Refunds</span>
                    <span className="font-mono text-rose-600">
                      -{formatCurrency(selectedCountry.metricData.refund_value)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Avg Order Value</span>
                    <span className="font-mono text-[#7657D6] font-semibold">
                      {formatCurrency(selectedCountry.metricData.average_order_value)}
                    </span>
                  </div>
                </div>
              ) : (
                <p className="text-slate-500 pt-2 border-t border-slate-100">
                  No commercial or refund activity recorded for this country in the active dataset.
                </p>
              )}
            </div>
          )}
        </motion.div>

        {/* Dynamic Color Legend & Unmatched Locations Report */}
        <div className="mt-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-semibold text-slate-600">
              {METRIC_OPTIONS.find((o) => o.key === metric)?.label} Scale:
            </span>
            <div className="flex items-center gap-1.5">
              <span className="font-mono text-[11px] text-slate-500">{formatMetricVal(minPositive)}</span>
              <div className="flex h-2.5 w-32 rounded-full overflow-hidden border border-slate-200">
                {BLUE_SCALE.map((hex) => (
                  <span key={hex} className="flex-1 h-full" style={{ backgroundColor: hex }} />
                ))}
              </div>
              <span className="font-mono text-[11px] text-slate-700 font-semibold">
                {formatMetricVal(maxPositive)}
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm border border-slate-300" style={{ backgroundColor: MISSING_COLOR }} />
              <span className="text-slate-500">No Data</span>
            </div>
            {(hasNegative || metric === 'revenue') && (
              <div className="flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-sm" style={{ backgroundColor: NEGATIVE_COLOR }} />
                <span className="text-rose-600 font-medium">Negative Net</span>
              </div>
            )}
          </div>

          {unmatchedLocations.length > 0 && (
            <button
              type="button"
              onClick={() => setShowUnmatched((prev) => !prev)}
              className="inline-flex items-center gap-1.5 text-amber-700 bg-amber-50 hover:bg-amber-100 border border-amber-200 px-2.5 py-1 rounded-lg font-medium transition-colors"
            >
              <AlertCircle className="w-3.5 h-3.5" />
              {unmatchedLocations.length} Unmapped / Microstate Location
              {unmatchedLocations.length > 1 ? 's' : ''}
            </button>
          )}
        </div>

        {showUnmatched && unmatchedLocations.length > 0 && (
          <div className="mt-3 p-3 rounded-lg bg-amber-50/70 border border-amber-200 text-xs">
            <div className="font-semibold text-amber-900 mb-1.5">
              Locations without 110m map polygons (included in KPIs &amp; Country Table):
            </div>
            <div className="flex flex-wrap gap-2">
              {unmatchedLocations.map((u) => (
                <span
                  key={u.rawCountry}
                  className="inline-flex items-center gap-1.5 px-2 py-1 rounded bg-white border border-amber-200 text-slate-700"
                >
                  <span className="font-semibold">{u.rawCountry}</span>
                  {u.isoAlpha3 && <span className="text-[10px] font-mono text-slate-500">({u.isoAlpha3})</span>}
                  <span className="font-mono text-[#2855B8]">{formatCurrency(u.metric.net_revenue)}</span>
                </span>
              ))}
            </div>
          </div>
        )}
      </AnimatedCard>
    </div>
  );
};
