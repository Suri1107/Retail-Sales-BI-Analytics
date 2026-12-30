import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  LayoutDashboard,
  ShoppingCart,
  Package,
  Users,
  Database,
  FileText,
  Settings,
  Sparkles,
  Bot,
  ChevronDown,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Layers,
  Circle,
  X,
  KeyRound,
  Activity,
  AlertTriangle,
  ArrowLeft,
  Shield,
  FileBarChart2,
  Gauge,
  BellRing,
  Sliders,
  Megaphone,
  CalendarClock,
  GitBranch,
} from 'lucide-react';
import { SubTabType, SectionType } from '../../types';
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

const ADMIN_NAV_GROUPS: {
  group: string;
  items: { id: AdminConsoleTabId; label: string; icon: React.ComponentType<{ className?: string }> }[];
}[] = [
  {
    group: 'MONITORING',
    items: [
      { id: 'command-center', label: 'Command Center', icon: LayoutDashboard },
      { id: 'users-360', label: 'Users 360°', icon: Users },
      { id: 'sessions-auth', label: 'Sessions & Auth', icon: KeyRound },
      { id: 'activity-analytics', label: 'Activity Analytics', icon: Activity },
      { id: 'api-metrics', label: 'API Metrics', icon: Gauge },
      { id: 'alerts-center', label: 'Alerts Center', icon: BellRing },
    ],
  },
  {
    group: 'DATA & OUTPUTS',
    items: [
      { id: 'dataset-vault', label: 'Dataset Vault', icon: Database },
      { id: 'bi-output-replay', label: 'BI Output Replay', icon: FileBarChart2 },
      { id: 'data-quality-alerts', label: 'Data Quality & Alerts', icon: AlertTriangle },
      { id: 'data-lineage', label: 'Data Lineage', icon: GitBranch },
    ],
  },
  {
    group: 'GOVERNANCE',
    items: [
      { id: 'system-governance', label: 'System & Governance', icon: Shield },
      { id: 'quotas-access', label: 'Quotas & Access', icon: Sliders },
      { id: 'announcements', label: 'Announcements', icon: Megaphone },
      { id: 'scheduled-digests', label: 'Scheduled Digests', icon: CalendarClock },
      { id: 'platform-modules', label: 'Platform Modules', icon: Layers },
    ],
  },
];

interface NavSection {
  id: SectionType;
  label: string;
  icon: React.ElementType;
  items: {
    id: SubTabType;
    label: string;
  }[];
}

const navSections: NavSection[] = [
  {
    id: 'dashboard',
    label: 'Dashboard',
    icon: LayoutDashboard,
    items: [
      { id: 'overview', label: 'Executive Overview' },
      { id: 'trends', label: 'Sales Trends' },
      { id: 'products', label: 'Product Velocity' },
      { id: 'customers', label: 'Customer RFM' },
      { id: 'geography', label: 'Geography' },
      { id: 'cancellations', label: 'Cancellations & Churn' },
      { id: 'data-quality', label: 'Data Quality Audit' },
      { id: 'growth-lab', label: 'Growth Lab' },
    ],
  },
  {
    id: 'sales',
    label: 'Sales',
    icon: ShoppingCart,
    items: [
      { id: 'sales-orders', label: 'Commercial Orders' },
      { id: 'sales-revenue', label: 'Revenue Reconciliation' },
    ],
  },
  {
    id: 'products',
    label: 'Products',
    icon: Package,
    items: [
      { id: 'products-catalog', label: 'Merchandising Catalog' },
      { id: 'products-inventory', label: 'Velocity Analysis' },
    ],
  },
  {
    id: 'customers',
    label: 'Customers',
    icon: Users,
    items: [
      { id: 'customers-directory', label: 'Customer Directory' },
      { id: 'customers-cohorts', label: 'LTV & Cohort Retention' },
    ],
  },
  {
    id: 'data-management',
    label: 'Data Management',
    icon: Database,
    items: [
      { id: 'data-uploads', label: 'Dataset Uploads' },
      { id: 'data-versions', label: 'Active Versions & Manifest' },
    ],
  },
  {
    id: 'reports',
    label: 'Reports',
    icon: FileText,
    items: [
      { id: 'reports-financial', label: 'Financial Statements' },
      { id: 'reports-audit', label: 'Audit Trail & Lineage' },
    ],
  },
  {
    id: 'machine-learning',
    label: 'Predictive Intelligence',
    icon: Sparkles,
    items: [
      { id: 'ml-dashboard', label: 'ML Analytics Hub' },
      { id: 'ml-forecast', label: 'Revenue Forecast' },
      { id: 'ml-segmentation', label: 'RFM Segmentation' },
      { id: 'ml-propensity', label: 'Purchase & Churn' },
      { id: 'ml-recommendations', label: 'Recommendations' },
      { id: 'ml-registry', label: 'Models & History' },
    ],
  },
  {
    id: 'agentic-ai',
    label: 'Agentic AI',
    icon: Bot,
    items: [
      { id: 'agent-assistant', label: 'AI BI Assistant' },
      { id: 'agent-anomalies', label: 'Anomaly Detection' },
      { id: 'agent-recommendations', label: 'AI Recommendations' },
      { id: 'agent-workflows', label: 'Workflow & Approvals' },
      { id: 'agent-history', label: 'Execution History' },
    ],
  },
  {
    id: 'administration',
    label: 'Administration',
    icon: Settings,
    items: [
      { id: 'admin-tenants', label: 'Tenant Directory' },
      { id: 'admin-security', label: 'Access Control (RBAC)' },
      { id: 'admin-activity', label: 'Activity & Logins' },
      { id: 'admin-settings', label: 'Users & Settings' },
    ],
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
  
  // Track open sections: Dashboard open by default
  const [openSections, setOpenSections] = useState<Record<string, boolean>>({
    dashboard: true,
    sales: false,
    products: false,
    customers: false,
    'data-management': false,
    reports: false,
    'machine-learning': false,
    'agentic-ai': false,
    administration: false,
  });

  // Automatically expand the section holding an externally selected activeTab
  useEffect(() => {
    const parent = navSections.find((sec) => sec.items.some((item) => item.id === activeTab));
    if (parent && !openSections[parent.id]) {
      setOpenSections((prev) => ({ ...prev, [parent.id]: true }));
    }
  }, [activeTab]);

  const toggleSection = (sectionId: string) => {
    setOpenSections((prev) => ({
      ...prev,
      [sectionId]: !prev[sectionId],
    }));
  };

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
          <nav className="p-3 space-y-5">
            {ADMIN_NAV_GROUPS.map((grp) => (
              <div key={grp.group} className="space-y-1">
                {!compact && (
                  <div className="px-3 pb-1 text-[10px] font-bold tracking-widest text-slate-400 uppercase">
                    {grp.group}
                  </div>
                )}
                {grp.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = activeAdminTab === item.id;
                  return (
                    <button
                      key={item.id}
                      data-sound="droplet"
                      title={compact ? item.label : undefined}
                      onMouseEnter={() => prefetchAdminTab(item.id)}
                      onFocus={() => prefetchAdminTab(item.id)}
                      onClick={() => {
                        onAdminTabChange?.(item.id);
                        onMobileClose?.();
                      }}
                      className={`relative w-full flex items-center ${compact ? 'justify-center px-2' : 'gap-2.5 px-3'} py-2.5 rounded-lg text-xs font-medium transition-all duration-150 active:scale-[0.98] ${
                        isActive ? 'text-white font-semibold' : 'text-slate-300 hover:text-white hover:bg-[#1C355E]/70'
                      }`}
                    >
                      {isActive && (
                        <motion.span
                          layoutId={shouldReduceMotion ? undefined : 'sidebar-admin-active-pill'}
                          transition={{ type: 'spring', stiffness: 360, damping: 30 }}
                          className="absolute inset-0 rounded-lg bg-[#2855B8] shadow-sm -z-0"
                        />
                      )}
                      <Icon className="w-4 h-4 relative z-10 flex-shrink-0" />
                      {!compact && <span className="relative z-10 truncate">{item.label}</span>}
                    </button>
                  );
                })}
              </div>
            ))}
          </nav>
        ) : (
        <nav className="p-3 space-y-1">
          {navSections.map((section) => {
            const Icon = section.icon;
            const isOpen = openSections[section.id];
            const hasActiveChild = section.items.some((item) => item.id === activeTab);

            return (
              <div key={section.id} className="space-y-0.5">
                {/* Section Header Button */}
                <button
                  onClick={() => {
                    if (compact) {
                      setIsCollapsed(false);
                      setOpenSections((prev) => ({ ...prev, [section.id]: true }));
                    } else {
                      toggleSection(section.id);
                    }
                  }}
                  title={compact ? section.label : undefined}
                  className={`w-full flex items-center ${compact ? 'justify-center px-2' : 'justify-between px-3'} py-2.5 rounded-lg text-xs font-semibold transition-all duration-150 ${
                    hasActiveChild && (!isOpen || compact)
                      ? 'text-white bg-[#1C355E]'
                      : 'text-slate-300 hover:text-white hover:bg-[#1C355E]/70'
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <Icon className="w-4 h-4 text-slate-300 flex-shrink-0" />
                    {!compact && <span>{section.label}</span>}
                  </div>
                  {!compact &&
                    (isOpen ? (
                      <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
                    ))}
                </button>

                {/* Subitems List */}
                <AnimatePresence initial={false}>
                  {!compact && isOpen && (
                    <motion.div
                      initial={shouldReduceMotion ? false : { opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={shouldReduceMotion ? undefined : { opacity: 0, height: 0 }}
                      transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
                      className="overflow-hidden pl-4 pr-1 py-1 space-y-1"
                    >
                      {section.items.map((item) => {
                        const isActive = activeTab === item.id;

                        return (
                          <button
                            key={item.id}
                            data-sound="droplet"
                            onMouseEnter={() => prefetchBiTab(item.id)}
                            onFocus={() => prefetchBiTab(item.id)}
                            onClick={() => {
                              onTabChange(item.id);
                              onMobileClose?.();
                            }}
                            className={`relative w-full text-left px-3 py-2 rounded-lg text-xs font-medium transition-all duration-150 active:scale-[0.98] block truncate ${
                              isActive
                                ? 'text-white font-semibold'
                                : 'text-slate-300 hover:text-white hover:bg-[#1C355E]/60'
                            }`}
                          >
                            {isActive && (
                              <motion.span
                                layoutId={shouldReduceMotion ? undefined : 'sidebar-active-pill'}
                                transition={{ type: 'spring', stiffness: 360, damping: 30 }}
                                className="absolute inset-0 rounded-lg bg-[#2855B8] shadow-sm -z-0"
                              />
                            )}
                            <span className="relative z-10">{item.label}</span>
                          </button>
                        );
                      })}
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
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
