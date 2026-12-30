import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  Activity,
  BarChart3,
  Bot,
  Command,
  CornerDownLeft,
  Database,
  FileText,
  Globe2,
  LayoutDashboard,
  LogOut,
  Maximize2,
  Moon,
  Package,
  RefreshCw,
  Search,
  Shield,
  Sparkles,
  Sun,
  Users,
} from 'lucide-react';
import { SubTabType } from '../../types';
import type { AdminConsoleTabId } from '../admin/User360Console';

interface CommandItem {
  id: string;
  label: string;
  category: 'BI Dashboard' | 'Admin Console' | 'Quick Action';
  keywords: string;
  icon: React.ComponentType<{ className?: string }>;
  onSelect: () => void;
}

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  isPlatformOwner: boolean;
  isAuthenticated: boolean;
  isDark: boolean;
  isPresentationMode: boolean;
  onSelectBiTab: (tab: SubTabType) => void;
  onSelectAdminTab: (tab: AdminConsoleTabId) => void;
  onToggleTheme: () => void;
  onTogglePresentationMode: () => void;
  onRefreshData: () => void;
  onSignOut: () => void;
}

const BI_TAB_COMMANDS: { id: SubTabType; label: string; keywords: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Executive Overview', keywords: 'kpi revenue summary home', icon: LayoutDashboard },
  { id: 'trends', label: 'Sales Trends', keywords: 'daily monthly growth time series', icon: BarChart3 },
  { id: 'products', label: 'Product Velocity', keywords: 'sku top sellers units', icon: Package },
  { id: 'customers', label: 'Customer RFM', keywords: 'segments loyalty recency frequency', icon: Users },
  { id: 'geography', label: 'Geography & Global Map', keywords: 'world map countries revenue', icon: Globe2 },
  { id: 'cancellations', label: 'Cancellations & Churn', keywords: 'returns refunds credit notes', icon: Activity },
  { id: 'data-quality', label: 'Data Quality Audit', keywords: 'quarantine anomalies completeness', icon: Database },
  { id: 'growth-lab', label: 'Growth Lab (Simulator & Bundles)', keywords: 'what if pricing simulator bundle goals tracker', icon: Sparkles },
  { id: 'sales-orders', label: 'Commercial Orders', keywords: 'invoices ledger transactions', icon: FileText },
  { id: 'sales-revenue', label: 'Revenue Reconciliation', keywords: 'gross net deductions waterfall', icon: FileText },
  { id: 'products-catalog', label: 'Merchandising Catalog', keywords: 'sku pricing directory', icon: Package },
  { id: 'products-inventory', label: 'Velocity Analysis', keywords: 'fast slow movers units per day', icon: Package },
  { id: 'customers-directory', label: 'Customer Directory', keywords: 'accounts spend directory', icon: Users },
  { id: 'customers-cohorts', label: 'LTV & Cohort Retention', keywords: 'cohort retention lifetime value', icon: Users },
  { id: 'data-uploads', label: 'Dataset Uploads', keywords: 'csv xlsx upload medallion pipeline', icon: Database },
  { id: 'data-versions', label: 'Active Versions & Manifest', keywords: 'fencing token active pointer manifest', icon: Database },
  { id: 'reports-financial', label: 'Financial Statements', keywords: 'export pdf xlsx csv statements', icon: FileText },
  { id: 'reports-audit', label: 'Audit Trail & Lineage', keywords: 'lineage logs compliance', icon: FileText },
  { id: 'ml-dashboard', label: 'ML Analytics Hub', keywords: 'machine learning models predictions', icon: Sparkles },
  { id: 'ml-forecast', label: 'Revenue Forecast', keywords: 'ml forecast predictions', icon: Sparkles },
  { id: 'ml-segmentation', label: 'RFM Segmentation (ML)', keywords: 'clusters kmeans segmentation', icon: Sparkles },
  { id: 'ml-propensity', label: 'Purchase & Churn Prediction', keywords: 'propensity 30 day churn', icon: Sparkles },
  { id: 'ml-recommendations', label: 'Product Recommendations', keywords: 'affinity collaborative filtering', icon: Sparkles },
  { id: 'ml-registry', label: 'Models & History', keywords: 'registry checksums training', icon: Sparkles },
  { id: 'agent-assistant', label: 'AI BI Agent', keywords: 'gemini assistant chat natural language', icon: Bot },
  { id: 'agent-anomalies', label: 'AI Anomaly Detection', keywords: 'spikes alerts anomalies', icon: Bot },
];

const ADMIN_TAB_COMMANDS: { id: AdminConsoleTabId; label: string; keywords: string }[] = [
  { id: 'command-center', label: 'Admin: Command Center', keywords: 'user360 live overview' },
  { id: 'users-360', label: 'Admin: Users 360°', keywords: 'directory accounts online' },
  { id: 'sessions-auth', label: 'Admin: Sessions & Auth', keywords: 'sign in out timeline' },
  { id: 'activity-analytics', label: 'Admin: Activity Analytics', keywords: 'tab opens telemetry' },
  { id: 'api-metrics', label: 'Admin: API Metrics', keywords: 'latency 4xx 5xx requests' },
  { id: 'alerts-center', label: 'Admin: Alerts Center', keywords: 'operational security alerts' },
  { id: 'dataset-vault', label: 'Admin: Dataset Vault', keywords: 'cross user uploads' },
  { id: 'bi-output-replay', label: 'Admin: BI Output Replay', keywords: 'snapshot charts schema' },
  { id: 'data-quality-alerts', label: 'Admin: Data Quality & Alerts', keywords: 'quarantine severity' },
  { id: 'data-lineage', label: 'Admin: Data Lineage Graph', keywords: 'medallion parquet adr' },
  { id: 'system-governance', label: 'Admin: System & Governance', keywords: 'grants pool health' },
  { id: 'quotas-access', label: 'Admin: Quotas & Access', keywords: 'limits suspend storage' },
  { id: 'announcements', label: 'Admin: Announcements', keywords: 'banners broadcast' },
  { id: 'scheduled-digests', label: 'Admin: Scheduled Digests', keywords: 'reports cron digest' },
];

function fuzzyMatch(query: string, text: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  const hay = text.toLowerCase();
  if (hay.includes(q)) return true;
  let qi = 0;
  for (let i = 0; i < hay.length && qi < q.length; i++) {
    if (hay[i] === q[qi]) qi++;
  }
  return qi === q.length;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  isOpen,
  onClose,
  isPlatformOwner,
  isAuthenticated,
  isDark,
  isPresentationMode,
  onSelectBiTab,
  onSelectAdminTab,
  onToggleTheme,
  onTogglePresentationMode,
  onRefreshData,
  onSignOut,
}) => {
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const shouldReduceMotion = useReducedMotion();

  const items = useMemo<CommandItem[]>(() => {
    const list: CommandItem[] = [];

    // Quick Actions
    list.push({
      id: 'action-theme',
      label: isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode',
      category: 'Quick Action',
      keywords: 'theme dark light moon sun appearance',
      icon: isDark ? Sun : Moon,
      onSelect: () => {
        onToggleTheme();
        onClose();
      },
    });
    list.push({
      id: 'action-presentation',
      label: isPresentationMode ? 'Exit Presentation Mode' : 'Enter Boardroom / Presentation Mode',
      category: 'Quick Action',
      keywords: 'fullscreen boardroom presentation hide sidebar',
      icon: Maximize2,
      onSelect: () => {
        onTogglePresentationMode();
        onClose();
      },
    });
    list.push({
      id: 'action-refresh',
      label: 'Refresh Dashboard Data',
      category: 'Quick Action',
      keywords: 'sync reload cache refresh',
      icon: RefreshCw,
      onSelect: () => {
        onRefreshData();
        onClose();
      },
    });
    if (isAuthenticated) {
      list.push({
        id: 'action-logout',
        label: 'Sign Out',
        category: 'Quick Action',
        keywords: 'logout exit session',
        icon: LogOut,
        onSelect: () => {
          onSignOut();
          onClose();
        },
      });
    }

    // BI Tabs
    for (const t of BI_TAB_COMMANDS) {
      list.push({
        id: `bi-${t.id}`,
        label: t.label,
        category: 'BI Dashboard',
        keywords: `${t.label} ${t.keywords} ${t.id}`,
        icon: t.icon,
        onSelect: () => {
          onSelectBiTab(t.id);
          onClose();
        },
      });
    }

    // Admin Console Tabs
    if (isPlatformOwner) {
      for (const a of ADMIN_TAB_COMMANDS) {
        list.push({
          id: `adm-${a.id}`,
          label: a.label,
          category: 'Admin Console',
          keywords: `${a.label} ${a.keywords} ${a.id}`,
          icon: Shield,
          onSelect: () => {
            onSelectAdminTab(a.id);
            onClose();
          },
        });
      }
    }

    return list;
  }, [
    isAuthenticated,
    isDark,
    isPlatformOwner,
    isPresentationMode,
    onClose,
    onRefreshData,
    onSelectAdminTab,
    onSelectBiTab,
    onSignOut,
    onTogglePresentationMode,
    onToggleTheme,
  ]);

  const filtered = useMemo(
    () => items.filter((item) => fuzzyMatch(query, `${item.label} ${item.category} ${item.keywords}`)).slice(0, 14),
    [items, query]
  );

  useEffect(() => {
    if (isOpen) {
      setQuery('');
      setActiveIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [isOpen]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((prev) => (filtered.length > 0 ? (prev + 1) % filtered.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((prev) => (filtered.length > 0 ? (prev - 1 + filtered.length) % filtered.length : 0));
    } else if (e.key === 'Enter' && filtered[activeIndex]) {
      e.preventDefault();
      filtered[activeIndex].onSelect();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    }
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
          />

          <motion.div
            initial={shouldReduceMotion ? false : { opacity: 0, scale: 0.96, y: -10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={shouldReduceMotion ? undefined : { opacity: 0, scale: 0.97, y: -6 }}
            transition={{ duration: 0.16 }}
            className="relative z-10 w-full max-w-xl rounded-2xl border border-[#E2E8F0] dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl overflow-hidden"
          >
            {/* Search Input */}
            <div className="flex items-center gap-3 px-4 py-3.5 border-b border-[#E5E9F2] dark:border-slate-800">
              <Search className="w-4 h-4 text-slate-400 shrink-0" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Jump to any dashboard tab, admin module, or quick action..."
                className="flex-1 bg-transparent text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none"
              />
              <kbd className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[10px] font-mono text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
                ESC
              </kbd>
            </div>

            {/* Results */}
            <div className="max-h-80 overflow-y-auto py-2 px-2 space-y-0.5">
              {filtered.length === 0 ? (
                <div className="py-10 text-center text-xs text-slate-500 dark:text-slate-400">
                  No matching tabs or actions found.
                </div>
              ) : (
                filtered.map((item, idx) => {
                  const Icon = item.icon;
                  const active = idx === activeIndex;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={item.onSelect}
                      className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl text-left text-xs transition-colors cursor-pointer ${
                        active
                          ? 'bg-[#2855B8] text-white'
                          : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-white' : 'text-[#2855B8] dark:text-blue-400'}`} />
                        <span className="font-semibold truncate">{item.label}</span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span
                          className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                            active
                              ? 'bg-white/20 text-white'
                              : 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400'
                          }`}
                        >
                          {item.category}
                        </span>
                        {active && <CornerDownLeft className="w-3.5 h-3.5 text-white/90" />}
                      </div>
                    </button>
                  );
                })
              )}
            </div>

            {/* Footer Hints */}
            <div className="px-4 py-2 border-t border-[#E5E9F2] dark:border-slate-800 bg-slate-50/80 dark:bg-slate-950/60 flex items-center justify-between text-[10px] text-slate-500 dark:text-slate-400">
              <div className="flex items-center gap-3">
                <span>↑↓ Navigate</span>
                <span>↵ Open</span>
                <span>Esc Close</span>
              </div>
              <div className="flex items-center gap-1 font-mono">
                <Command className="w-3 h-3" />
                <span>K</span>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};
