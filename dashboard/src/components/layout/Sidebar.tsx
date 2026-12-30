import React, { useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  LayoutDashboard,
  ShoppingCart,
  Package,
  Users,
  Database,
  Sparkles,
  ChevronsLeft,
  ChevronsRight,
  Layers,
  Circle,
  X,
  ArrowLeft,
  Shield,
  Gauge,
  BellRing,
} from 'lucide-react';
import { SubTabType } from '../../types';
import { useAuth } from '../../context/AuthContext';
import type { AdminConsoleTabId } from '../admin/User360Console';
import { prefetchAdminTab, prefetchBiTab } from '../../utils/prefetchTabs';

interface SidebarProps {
  activeTab: SubTabType;
  onTabChange: (tab: SubTabType) => void;
  mobileOpen?: boolean;
  onMobileClose?: () => void;
  isAdminMode?: boolean;
  activeAdminTab?: AdminConsoleTabId;
  onAdminTabChange?: (tab: AdminConsoleTabId) => void;
  onExitAdmin?: () => void;
}

const ADMIN_TOP_TABS: {
  id: string;
  label: string;
  defaultTab: AdminConsoleTabId;
  prefetchTabs: AdminConsoleTabId[];
  icon: React.ComponentType<{ className?: string }>;
  matches: (tab: AdminConsoleTabId) => boolean;
}[] = [
  {
    id: 'command-center',
    label: 'Command Center',
    defaultTab: 'command-center',
    prefetchTabs: ['command-center'],
    icon: LayoutDashboard,
    matches: (t) => t === 'command-center',
  },
  {
    id: 'users-group',
    label: 'Users & Activity',
    defaultTab: 'users-360',
    prefetchTabs: ['users-360', 'sessions-auth', 'activity-analytics'],
    icon: Users,
    matches: (t) => t === 'users-360' || t === 'sessions-auth' || t === 'activity-analytics',
  },
  {
    id: 'datasets-group',
    label: 'Datasets & Lineage',
    defaultTab: 'dataset-vault',
    prefetchTabs: ['dataset-vault', 'bi-output-replay', 'data-lineage'],
    icon: Database,
    matches: (t) => t === 'dataset-vault' || t === 'bi-output-replay' || t === 'data-lineage',
  },
  {
    id: 'alerts-group',
    label: 'Alerts & Quality',
    defaultTab: 'alerts-center',
    prefetchTabs: ['alerts-center', 'data-quality-alerts'],
    icon: BellRing,
    matches: (t) => t === 'alerts-center' || t === 'data-quality-alerts',
  },
  {
    id: 'access-group',
    label: 'Access & Quotas',
    defaultTab: 'system-governance',
    prefetchTabs: ['system-governance', 'quotas-access'],
    icon: Shield,
    matches: (t) => t === 'system-governance' || t === 'quotas-access',
  },
  {
    id: 'system-group',
    label: 'System & Comms',
    defaultTab: 'api-metrics',
    prefetchTabs: ['api-metrics', 'announcements', 'scheduled-digests'],
    icon: Gauge,
    matches: (t) =>
      t === 'api-metrics' || t === 'announcements' || t === 'scheduled-digests' || t === 'platform-modules',
  },
];

const BI_TOP_TABS: {
  id: string;
  label: string;
  defaultTab: SubTabType;
  prefetchTabs: SubTabType[];
  icon: React.ComponentType<{ className?: string }>;
  matches: (tab: SubTabType) => boolean;
}[] = [
  {
    id: 'overview',
    label: 'Overview',
    defaultTab: 'overview',
    prefetchTabs: ['overview'],
    icon: LayoutDashboard,
    matches: (t) => t === 'overview',
  },
  {
    id: 'sales-group',
    label: 'Sales',
    defaultTab: 'trends',
    prefetchTabs: ['trends', 'sales-orders', 'geography'],
    icon: ShoppingCart,
    matches: (t) => t === 'trends' || t === 'sales-orders' || t === 'sales-revenue' || t === 'geography',
  },
  {
    id: 'products-group',
    label: 'Products',
    defaultTab: 'products',
    prefetchTabs: ['products', 'products-catalog', 'ml-recommendations'],
    icon: Package,
    matches: (t) =>
      t === 'products' || t === 'products-catalog' || t === 'products-inventory' || t === 'ml-recommendations',
  },
  {
    id: 'customers-group',
    label: 'Customers',
    defaultTab: 'customers',
    prefetchTabs: ['customers', 'customers-directory', 'cancellations'],
    icon: Users,
    matches: (t) =>
      t === 'customers' || t === 'customers-directory' || t === 'customers-cohorts' || t === 'cancellations',
  },
  {
    id: 'growth-lab',
    label: 'Growth Lab',
    defaultTab: 'growth-lab',
    prefetchTabs: ['growth-lab', 'ml-dashboard', 'agent-assistant'],
    icon: Sparkles,
    matches: (t) =>
      t === 'growth-lab' || (t.startsWith('ml-') && t !== 'ml-recommendations') || t.startsWith('agent-'),
  },
  {
    id: 'data-group',
    label: 'Data & Reports',
    defaultTab: 'data-uploads',
    prefetchTabs: ['data-uploads', 'reports-financial', 'data-quality'],
    icon: Database,
    matches: (t) =>
      t.startsWith('data-') || t === 'data-quality' || t.startsWith('reports-') || t.startsWith('admin-'),
  },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onTabChange,
  mobileOpen = false,
  onMobileClose,
  isAdminMode = false,
  activeAdminTab = 'command-center',
  onAdminTabChange,
  onExitAdmin,
}) => {
  const { tenantId, user } = useAuth();
  const displayTenantId = user?.tenant_id?.startsWith('WS_') ? user.tenant_id : (tenantId || 'TENANT_DEFAULT');
  const shouldReduceMotion = useReducedMotion();
  const [isCollapsed, setIsCollapsed] = useState<boolean>(false);

  const renderNavBody = (compact: boolean) => (
    <>
      {/* Top Header & Brand */}
      <div className="overflow-y-auto sidebar-scroll flex-1">
        <div className={`flex items-center ${compact ? 'justify-center px-3' : 'justify-between px-5'} py-5 border-b border-[#1C355E]/60`}>
          <div className="flex items-center gap-3">
            {/* Custom 3-bar logo */}
            <div className="flex items-end gap-1 h-7 flex-shrink-0">
              <span className="w-1.5 h-4 rounded-sm bg-[#25B8BA]" />
              <span className="w-1.5 h-6 rounded-sm bg-[#2855B8]" />
              <span className="w-1.5 h-5 rounded-sm bg-[#7657D6]" />
            </div>
            {!compact && (
              <div>
                <h1 className="text-sm font-bold tracking-tight text-white leading-none">
                  Retail Sales BI
                </h1>
                <p className="text-[9px] text-[#25B8BA] font-semibold tracking-widest mt-1 uppercase">
                  ANALYTICS PLATFORM
                </p>
              </div>
            )}
          </div>
          {onMobileClose && mobileOpen ? (
            <button
              onClick={onMobileClose}
              aria-label="Close navigation menu"
              className="md:hidden text-slate-400 hover:text-white transition-colors p-1 rounded-md hover:bg-[#1C355E]"
            >
              <X className="w-4 h-4" />
            </button>
          ) : (
            <button
              onClick={() => setIsCollapsed((prev) => !prev)}
              aria-label={compact ? 'Expand sidebar' : 'Collapse sidebar'}
              className="hidden md:inline-flex text-slate-400 hover:text-white transition-colors p-1 rounded-md hover:bg-[#1C355E]"
            >
              {compact ? <ChevronsRight className="w-4 h-4" /> : <ChevronsLeft className="w-4 h-4" />}
            </button>
          )}
        </div>

        {/* Navigation Sections */}
        {isAdminMode ? (
          <nav className="p-3 space-y-1.5">
            {!compact && (
              <div className="px-3 pb-1 text-[10px] font-bold tracking-widest text-slate-400 uppercase">
                ADMIN CONSOLE
              </div>
            )}
            {ADMIN_TOP_TABS.map((item) => {
              const Icon = item.icon;
              const isActive = item.matches(activeAdminTab);
              return (
                <button
                  key={item.id}
                  data-sound="droplet"
                  title={compact ? item.label : undefined}
                  onMouseEnter={() => item.prefetchTabs.forEach((t) => prefetchAdminTab(t))}
                  onFocus={() => item.prefetchTabs.forEach((t) => prefetchAdminTab(t))}
                  onClick={() => {
                    if (!isActive) {
                      onAdminTabChange?.(item.defaultTab);
                    }
                    onMobileClose?.();
                  }}
                  className={`relative w-full flex items-center ${compact ? 'justify-center px-2' : 'gap-3 px-3.5'} py-3 rounded-xl text-xs font-medium transition-all duration-150 active:scale-[0.98] cursor-pointer ${
                    isActive ? 'text-white font-semibold' : 'text-slate-300 hover:text-white hover:bg-[#1C355E]/70'
                  }`}
                >
                  {isActive && (
                    <motion.span
                      layoutId={shouldReduceMotion ? undefined : 'sidebar-admin-active-pill'}
                      transition={{ type: 'spring', stiffness: 360, damping: 30 }}
                      className="absolute inset-0 rounded-xl bg-[#2855B8] shadow-sm -z-0"
                    />
                  )}
                  <Icon className="w-4 h-4 relative z-10 flex-shrink-0" />
                  {!compact && <span className="relative z-10 truncate">{item.label}</span>}
                </button>
              );
            })}
          </nav>
        ) : (
        <nav className="p-3 space-y-1.5">
          {!compact && (
            <div className="px-3 pb-1 text-[10px] font-bold tracking-widest text-slate-400 uppercase">
              ANALYTICS WORKSPACE
            </div>
          )}
          {BI_TOP_TABS.map((item) => {
            const Icon = item.icon;
            const isActive = item.matches(activeTab);

            return (
              <button
                key={item.id}
                data-sound="droplet"
                title={compact ? item.label : undefined}
                onMouseEnter={() => item.prefetchTabs.forEach((t) => prefetchBiTab(t))}
                onFocus={() => item.prefetchTabs.forEach((t) => prefetchBiTab(t))}
                onClick={() => {
                  if (!isActive) {
                    onTabChange(item.defaultTab);
                  }
                  onMobileClose?.();
                }}
                className={`relative w-full flex items-center ${compact ? 'justify-center px-2' : 'gap-3 px-3.5'} py-3 rounded-xl text-xs font-medium transition-all duration-150 active:scale-[0.98] cursor-pointer ${
                  isActive
                    ? 'text-white font-semibold'
                    : 'text-slate-300 hover:text-white hover:bg-[#1C355E]/70'
                }`}
              >
                {isActive && (
                  <motion.span
                    layoutId={shouldReduceMotion ? undefined : 'sidebar-active-pill'}
                    transition={{ type: 'spring', stiffness: 360, damping: 30 }}
                    className="absolute inset-0 rounded-xl bg-[#2855B8] shadow-sm -z-0"
                  />
                )}
                <Icon className="w-4 h-4 relative z-10 flex-shrink-0" />
                {!compact && <span className="relative z-10 truncate">{item.label}</span>}
              </button>
            );
          })}
        </nav>
        )}
      </div>

      {/* Bottom Status Panel matching Reference Image */}
      {!compact && (
        <div className="p-4 border-t border-[#1C355E] bg-[#11203A] space-y-3">
          {isAdminMode && onExitAdmin && (
            <button
              onClick={() => {
                onExitAdmin();
                onMobileClose?.();
              }}
              className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-[#0E1B33] hover:bg-[#1C355E] border border-[#223E6E] text-xs font-semibold text-slate-200 transition-colors cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Switch to BI Workspace</span>
            </button>
          )}

          {/* Active Tenant / Admin Console Card */}
          <div className="p-3 rounded-xl bg-[#0E1B33] border border-[#223E6E] flex items-center gap-2.5 shadow-inner">
            <div className="w-7 h-7 rounded-lg bg-[#2855B8]/20 flex items-center justify-center text-[#25B8BA]">
              {isAdminMode ? <Shield className="w-4 h-4" /> : <Layers className="w-4 h-4" />}
            </div>
            <div className="overflow-hidden">
              <div className="text-[9px] uppercase font-mono tracking-wider text-slate-400 font-semibold">
                {isAdminMode ? 'ADMIN CONSOLE' : 'ACTIVE TENANT'}
              </div>
              <div className="text-xs font-semibold text-white truncate flex items-center gap-1.5 font-mono mt-0.5">
                <span className="w-2 h-2 rounded-full bg-[#10B981]" />
                {isAdminMode ? 'Root Owner' : displayTenantId}
              </div>
            </div>
          </div>

          {/* Active Sync & Gold Views Indicator */}
          <div className="flex items-center justify-between text-[11px] text-slate-400 px-1 font-medium">
            <span className="flex items-center gap-1.5">
              <Circle className="w-2 h-2 fill-[#10B981] text-[#10B981] animate-pulse" />
              Active Sync
            </span>
            <span className="flex items-center gap-1 text-slate-400">
              <Database className="w-3.5 h-3.5 text-slate-400" />
              Gold Views
            </span>
          </div>
        </div>
      )}
    </>
  );

  return (
    <>
      {/* Desktop & Tablet Sidebar */}
      <aside
        className={`hidden md:flex ${
          isCollapsed ? 'w-20' : 'w-64'
        } min-h-screen flex-shrink-0 flex-col justify-between bg-[#152747] text-white z-30 sticky top-0 h-screen select-none border-r border-[#1C355E] transition-[width] duration-200`}
      >
        {renderNavBody(isCollapsed)}
      </aside>

      {/* Mobile Slide-Over Navigation Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-50 md:hidden flex">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={onMobileClose}
              className="fixed inset-0 bg-[#0F1B33]/60 backdrop-blur-xs"
            />
            <motion.aside
              initial={shouldReduceMotion ? false : { x: -260 }}
              animate={{ x: 0 }}
              exit={shouldReduceMotion ? undefined : { x: -260 }}
              transition={{ type: 'spring', stiffness: 340, damping: 32 }}
              className="relative w-64 max-w-[82vw] h-full flex flex-col justify-between bg-[#152747] text-white z-10 select-none border-r border-[#1C355E] shadow-2xl"
            >
              {renderNavBody(false)}
            </motion.aside>
          </div>
        )}
      </AnimatePresence>
    </>
  );
};
