import React, { Suspense, lazy, useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { SubTabType } from './types';
import { AuthProvider, useAuth } from './context/AuthContext';
import { CurrencyProvider } from './context/CurrencyContext';
import { SoundProvider, useSound } from './context/SoundContext';
import { ThemeProvider, useTheme } from './context/ThemeContext';
import { apiService, clearClientAnalyticsCache } from './services/api';
import { AuroraBackground } from './components/common/AuroraBackground';
import { LoadingSkeleton } from './components/common/LoadingSkeleton';
import { Sidebar } from './components/layout/Sidebar';
import { Header } from './components/layout/Header';
import { CommandPalette } from './components/layout/CommandPalette';
import { LoginModal } from './components/auth/LoginModal';
import { OverviewTab } from './components/tabs/OverviewTab';
import { useTabTelemetry } from './hooks/useTabTelemetry';
import type { AdminConsoleTabId } from './components/admin/User360Console';
import { prefetchBiTab, prefetchHighTrafficTabs } from './utils/prefetchTabs';

const BI_SUBTAB_GROUPS: {
  groupLabel: string;
  matches: (tab: SubTabType) => boolean;
  items: { id: SubTabType; label: string }[];
}[] = [
  {
    groupLabel: 'Sales',
    matches: (t) => t === 'trends' || t === 'sales-orders' || t === 'sales-revenue' || t === 'geography',
    items: [
      { id: 'trends', label: 'Trends' },
      { id: 'sales-orders', label: 'Commercial Orders' },
      { id: 'sales-revenue', label: 'Revenue Reconciliation' },
      { id: 'geography', label: 'Geography' },
    ],
  },
  {
    groupLabel: 'Products',
    matches: (t) =>
      t === 'products' || t === 'products-catalog' || t === 'products-inventory' || t === 'ml-recommendations',
    items: [
      { id: 'products', label: 'Catalog & Velocity' },
      { id: 'products-catalog', label: 'Merchandising Catalog' },
      { id: 'products-inventory', label: 'Velocity Analysis' },
      { id: 'ml-recommendations', label: 'Recommendations & Bundles' },
    ],
  },
  {
    groupLabel: 'Customers',
    matches: (t) =>
      t === 'customers' || t === 'customers-directory' || t === 'customers-cohorts' || t === 'cancellations',
    items: [
      { id: 'customers', label: 'Segments & RFM' },
      { id: 'customers-directory', label: 'Customer Directory' },
      { id: 'customers-cohorts', label: 'LTV & Cohorts' },
      { id: 'cancellations', label: 'Cancellations & Churn' },
    ],
  },
  {
    groupLabel: 'Growth Lab',
    matches: (t) =>
      t === 'growth-lab' || (t.startsWith('ml-') && t !== 'ml-recommendations') || t.startsWith('agent-'),
    items: [
      { id: 'growth-lab', label: 'What-If, Bundles & Goals' },
      { id: 'ml-dashboard', label: 'AI & Forecasts Hub' },
      { id: 'ml-forecast', label: 'Revenue Forecast' },
      { id: 'ml-propensity', label: 'Purchase & Churn ML' },
      { id: 'agent-assistant', label: 'AI BI Agent' },
      { id: 'agent-anomalies', label: 'Anomaly Detection' },
    ],
  },
  {
    groupLabel: 'Data & Reports',
    matches: (t) =>
      t.startsWith('data-') || t === 'data-quality' || t.startsWith('reports-') || t.startsWith('admin-'),
    items: [
      { id: 'data-uploads', label: 'Upload & Process' },
      { id: 'data-versions', label: 'Active Versions' },
      { id: 'reports-financial', label: 'Exports & Reports' },
      { id: 'reports-audit', label: 'Audit & Lineage' },
      { id: 'data-quality', label: 'Data Quality Audit' },
    ],
  },
];

// Lazy-loaded inactive tabs & admin console so initial shell loads under 1 second
const AnnouncementBanner = lazy(() => import('./components/layout/AnnouncementBanner').then((m) => ({ default: m.AnnouncementBanner })));
const TrendsTab = lazy(() => import('./components/tabs/TrendsTab').then((m) => ({ default: m.TrendsTab })));
const ProductsTab = lazy(() => import('./components/tabs/ProductsTab').then((m) => ({ default: m.ProductsTab })));
const CustomersTab = lazy(() => import('./components/tabs/CustomersTab').then((m) => ({ default: m.CustomersTab })));
const GeographyTab = lazy(() => import('./components/tabs/GeographyTab').then((m) => ({ default: m.GeographyTab })));
const CancellationsTab = lazy(() => import('./components/tabs/CancellationsTab').then((m) => ({ default: m.CancellationsTab })));
const DataQualityTab = lazy(() => import('./components/tabs/DataQualityTab').then((m) => ({ default: m.DataQualityTab })));
const GrowthLabTab = lazy(() => import('./components/tabs/GrowthLabTab').then((m) => ({ default: m.GrowthLabTab })));
const SalesViews = lazy(() => import('./components/views/SalesViews').then((m) => ({ default: m.SalesViews })));
const ProductViews = lazy(() => import('./components/views/ProductViews').then((m) => ({ default: m.ProductViews })));
const CustomerViews = lazy(() => import('./components/views/CustomerViews').then((m) => ({ default: m.CustomerViews })));
const DataManagementViews = lazy(() => import('./components/views/DataManagementViews').then((m) => ({ default: m.DataManagementViews })));
const ReportsViews = lazy(() => import('./components/views/ReportsViews').then((m) => ({ default: m.ReportsViews })));
const AdminViews = lazy(() => import('./components/views/AdminViews').then((m) => ({ default: m.AdminViews })));
const MachineLearningViews = lazy(() => import('./components/views/MachineLearningViews').then((m) => ({ default: m.MachineLearningViews })));
const AgenticAIViews = lazy(() => import('./components/views/AgenticAIViews').then((m) => ({ default: m.AgenticAIViews })));
const PlatformAdminDashboard = lazy(() => import('./components/views/PlatformAdminDashboard').then((m) => ({ default: m.PlatformAdminDashboard })));

const DashboardContent: React.FC = () => {
  const { isAuthenticated, user, isLoginModalOpen, openLoginModal, closeLoginModal, logout } = useAuth();
  const { playSound } = useSound();
  const { isDark, toggleTheme } = useTheme();
  const shouldReduceMotion = useReducedMotion();
  const [activeTab, setActiveTab] = useState<SubTabType>('overview');
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);
  const [showAdminConsole, setShowAdminConsole] = useState<boolean>(false);
  const [activeAdminTab, setActiveAdminTab] = useState<AdminConsoleTabId>('command-center');
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState<boolean>(false);
  const [isPresentationMode, setIsPresentationMode] = useState<boolean>(false);

  const isPlatformOwner = Boolean(user?.is_platform_owner);

  // Global keyboard shortcuts: Ctrl+K / Cmd+K (Command Palette) & Esc (Exit Presentation Mode)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsCommandPaletteOpen((prev) => !prev);
      } else if (e.key === 'Escape' && isPresentationMode && !isCommandPaletteOpen) {
        setIsPresentationMode(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isCommandPaletteOpen, isPresentationMode]);

  // Fire-and-forget tab-open + dwell telemetry (only when authenticated and outside PlatformAdminDashboard)
  useTabTelemetry(activeTab, isAuthenticated && !(isPlatformOwner && showAdminConsole));

  useEffect(() => {
    if (isAuthenticated && user?.is_platform_owner) {
      setShowAdminConsole(true);
    } else if (!isAuthenticated) {
      setShowAdminConsole(false);
    }
  }, [isAuthenticated, user?.is_platform_owner]);

  const handleTabChange = (tab: SubTabType) => {
    setMobileMenuOpen(false);
    if (tab !== activeTab) {
      playSound('droplet');
      setActiveTab(tab);
    }
  };

  // Restore saved default tab preference from MySQL upon authentication
  useEffect(() => {
    if (!isAuthenticated) return;
    prefetchHighTrafficTabs();
    apiService
      .getUserPreferences()
      .then((prefs) => {
        if (prefs?.default_tab) {
          setActiveTab(prefs.default_tab as SubTabType);
        }
      })
      .catch(() => {});
  }, [isAuthenticated]);

  const handleRefresh = () => {
    clearClientAnalyticsCache();
    setIsRefreshing(true);
    setRefreshTrigger((prev) => prev + 1);
    setTimeout(() => {
      setIsRefreshing(false);
    }, 600);
  };

  const renderActiveTab = () => {
    switch (activeTab) {
      // 1. Dashboard Subtabs
      case 'overview':
        return <OverviewTab refreshTrigger={refreshTrigger} onNavigateTab={handleTabChange} />;
      case 'trends':
        return <TrendsTab refreshTrigger={refreshTrigger} />;
      case 'products':
        return <ProductsTab refreshTrigger={refreshTrigger} />;
      case 'customers':
        return <CustomersTab refreshTrigger={refreshTrigger} />;
      case 'geography':
        return <GeographyTab refreshTrigger={refreshTrigger} />;
      case 'cancellations':
        return <CancellationsTab refreshTrigger={refreshTrigger} />;
      case 'data-quality':
        return <DataQualityTab refreshTrigger={refreshTrigger} />;
      case 'growth-lab':
        return <GrowthLabTab refreshTrigger={refreshTrigger} />;

      // 2. Sales Subtabs
      case 'sales-orders':
      case 'sales-revenue':
        return <SalesViews viewType={activeTab} refreshTrigger={refreshTrigger} />;

      // 3. Products Subtabs
      case 'products-catalog':
      case 'products-inventory':
        return <ProductViews viewType={activeTab} refreshTrigger={refreshTrigger} />;

      // 4. Customers Subtabs
      case 'customers-directory':
      case 'customers-cohorts':
        return <CustomerViews viewType={activeTab} refreshTrigger={refreshTrigger} />;

      // 5. Data Management Subtabs
      case 'data-uploads':
      case 'data-versions':
        return <DataManagementViews viewType={activeTab} refreshTrigger={refreshTrigger} />;

      // 6. Reports Subtabs
      case 'reports-financial':
      case 'reports-audit':
        return <ReportsViews viewType={activeTab} refreshTrigger={refreshTrigger} />;

      // 7. Administration Subtabs
      case 'admin-tenants':
      case 'admin-security':
      case 'admin-activity':
      case 'admin-settings':
        return <AdminViews viewType={activeTab} refreshTrigger={refreshTrigger} />;

      // 8. Machine Learning Subtabs
      case 'ml-dashboard':
      case 'ml-forecast':
      case 'ml-segmentation':
      case 'ml-propensity':
      case 'ml-recommendations':
      case 'ml-registry':
        return <MachineLearningViews viewType={activeTab} refreshTrigger={refreshTrigger} />;

      // 9. Agentic AI Subtabs (Milestone 13)
      case 'agent-assistant':
      case 'agent-anomalies':
      case 'agent-recommendations':
      case 'agent-workflows':
      case 'agent-history':
        return <AgenticAIViews viewType={activeTab} refreshTrigger={refreshTrigger} />;

      default:
        return <OverviewTab refreshTrigger={refreshTrigger} onNavigateTab={handleTabChange} />;
    }
  };

  return (
    <div className="relative min-h-screen bg-[#F5F7FC] dark:bg-[#0B1220] text-slate-800 dark:text-slate-100 flex flex-col antialiased transition-colors">
      {/* Background Ambience */}
      <AuroraBackground />

      {/* Main Two-Column Structure: Navy Sidebar + Content Canvas */}
      <div className="relative z-10 flex min-h-screen w-full">
        {/* Navigation Sidebar (hidden in Boardroom/Presentation Mode) */}
        {!isPresentationMode && (
          <Sidebar
            activeTab={activeTab}
            onTabChange={handleTabChange}
            mobileOpen={mobileMenuOpen}
            onMobileClose={() => setMobileMenuOpen(false)}
            isAdminMode={isPlatformOwner && showAdminConsole}
            activeAdminTab={activeAdminTab}
            onAdminTabChange={(tab) => {
              playSound('droplet');
              setActiveAdminTab(tab);
            }}
            onExitAdmin={() => setShowAdminConsole(false)}
          />
        )}

        {/* Primary Content Canvas */}
        <div className="flex-1 flex flex-col min-w-0">
          {!isPresentationMode && (
            <Header
              onRefresh={handleRefresh}
              isRefreshing={isRefreshing}
              onOpenLoginModal={openLoginModal}
              onOpenMobileMenu={() => setMobileMenuOpen(true)}
              isAdminMode={isPlatformOwner && showAdminConsole}
              onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
              isPresentationMode={isPresentationMode}
              onTogglePresentationMode={() => setIsPresentationMode((prev) => !prev)}
            />
          )}

          <main className="flex-1 overflow-y-auto">
            <Suspense fallback={<LoadingSkeleton rows={6} className="p-6" />}>
              {isPlatformOwner && showAdminConsole ? (
                <PlatformAdminDashboard
                  activeAdminTab={activeAdminTab}
                  onAdminTabChange={(tab) => {
                    playSound('droplet');
                    setActiveAdminTab(tab);
                  }}
                  onExitAdmin={() => setShowAdminConsole(false)}
                />
              ) : (
                <AnimatePresence mode="wait">
                  <motion.div
                    key={`${activeTab}-${isAuthenticated ? 'auth' : 'guest'}`}
                    initial={shouldReduceMotion ? false : { opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={shouldReduceMotion ? undefined : { opacity: 0, y: -8 }}
                    transition={{ type: 'spring', stiffness: 320, damping: 28, mass: 0.75 }}
                  >
                    {isPlatformOwner && (
                      <div className="px-6 pt-4">
                        <button
                          onClick={() => setShowAdminConsole(true)}
                          className="px-3.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold shadow-sm cursor-pointer"
                        >
                          Open Private Admin Dashboard
                        </button>
                      </div>
                    )}
                    <Suspense fallback={null}>
                      <AnnouncementBanner />
                    </Suspense>
                    {(() => {
                      const activeGroup = BI_SUBTAB_GROUPS.find((g) => g.matches(activeTab));
                      if (!activeGroup) return null;
                      return (
                        <div className="px-6 pt-4 pb-1 flex items-center gap-2 overflow-x-auto flex-wrap">
                          <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mr-1">
                            {activeGroup.groupLabel}
                          </span>
                          <div className="inline-flex flex-wrap items-center gap-1 p-1 rounded-xl bg-white dark:bg-slate-900 border border-[#E5E9F2] dark:border-slate-800 shadow-xs">
                            {activeGroup.items.map((sub) => {
                              const isSubActive = activeTab === sub.id;
                              return (
                                <button
                                  key={sub.id}
                                  type="button"
                                  onMouseEnter={() => prefetchBiTab(sub.id)}
                                  onFocus={() => prefetchBiTab(sub.id)}
                                  onClick={() => handleTabChange(sub.id)}
                                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer whitespace-nowrap ${
                                    isSubActive
                                      ? 'bg-[#2855B8] text-white shadow-xs'
                                      : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                                  }`}
                                >
                                  {sub.label}
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      );
                    })()}
                    {renderActiveTab()}
                  </motion.div>
                </AnimatePresence>
              )}
            </Suspense>
          </main>
        </div>
      </div>

      {/* Floating Exit Presentation Mode Pill */}
      {isPresentationMode && (
        <button
          type="button"
          onClick={() => setIsPresentationMode(false)}
          className="fixed bottom-5 right-5 z-40 px-4 py-2 rounded-full bg-slate-900/90 hover:bg-slate-800 text-white text-xs font-semibold border border-slate-700 shadow-xl backdrop-blur-xs cursor-pointer transition-all"
        >
          Exit Presentation (Esc)
        </button>
      )}

      {/* Ctrl+K / Cmd+K Command Palette */}
      <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        isPlatformOwner={isPlatformOwner}
        isAuthenticated={isAuthenticated}
        isDark={isDark}
        isPresentationMode={isPresentationMode}
        onSelectBiTab={(tab) => {
          setShowAdminConsole(false);
          handleTabChange(tab);
        }}
        onSelectAdminTab={(tab) => {
          setShowAdminConsole(true);
          playSound('droplet');
          setActiveAdminTab(tab);
        }}
        onToggleTheme={toggleTheme}
        onTogglePresentationMode={() => setIsPresentationMode((prev) => !prev)}
        onRefreshData={handleRefresh}
        onSignOut={logout}
      />

      {/* Authentication Modal */}
      <LoginModal isOpen={isLoginModalOpen} onClose={closeLoginModal} />
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <SoundProvider>
        <AuthProvider>
          <CurrencyProvider>
            <DashboardContent />
          </CurrencyProvider>
        </AuthProvider>
      </SoundProvider>
    </ThemeProvider>
  );
};

export default App;
