import React, { Suspense, lazy, useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { SubTabType } from './types';
import { AuthProvider, useAuth } from './context/AuthContext';
import { CurrencyProvider } from './context/CurrencyContext';
import { SoundProvider, useSound } from './context/SoundContext';
import { apiService, clearClientAnalyticsCache } from './services/api';
import { AuroraBackground } from './components/common/AuroraBackground';
import { LoadingSkeleton } from './components/common/LoadingSkeleton';
import { Sidebar } from './components/layout/Sidebar';
import { Header } from './components/layout/Header';
import { LoginModal } from './components/auth/LoginModal';
import { OverviewTab } from './components/tabs/OverviewTab';
import { useTabTelemetry } from './hooks/useTabTelemetry';
import type { AdminConsoleTabId } from './components/admin/User360Console';
import { prefetchHighTrafficTabs } from './utils/prefetchTabs';

// Lazy-loaded inactive tabs & admin console so initial shell loads under 1 second
const AnnouncementBanner = lazy(() => import('./components/layout/AnnouncementBanner').then((m) => ({ default: m.AnnouncementBanner })));
const TrendsTab = lazy(() => import('./components/tabs/TrendsTab').then((m) => ({ default: m.TrendsTab })));
const ProductsTab = lazy(() => import('./components/tabs/ProductsTab').then((m) => ({ default: m.ProductsTab })));
const CustomersTab = lazy(() => import('./components/tabs/CustomersTab').then((m) => ({ default: m.CustomersTab })));
const GeographyTab = lazy(() => import('./components/tabs/GeographyTab').then((m) => ({ default: m.GeographyTab })));
const CancellationsTab = lazy(() => import('./components/tabs/CancellationsTab').then((m) => ({ default: m.CancellationsTab })));
const DataQualityTab = lazy(() => import('./components/tabs/DataQualityTab').then((m) => ({ default: m.DataQualityTab })));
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
  const { isAuthenticated, user, isLoginModalOpen, openLoginModal, closeLoginModal } = useAuth();
  const { playSound } = useSound();
  const shouldReduceMotion = useReducedMotion();
  const [activeTab, setActiveTab] = useState<SubTabType>('overview');
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);
  const [showAdminConsole, setShowAdminConsole] = useState<boolean>(false);
  const [activeAdminTab, setActiveAdminTab] = useState<AdminConsoleTabId>('command-center');

  const isPlatformOwner = Boolean(user?.is_platform_owner);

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
    <div className="relative min-h-screen bg-[#F5F7FC] text-slate-800 flex flex-col antialiased">
      {/* Background Ambience */}
      <AuroraBackground />

      {/* Main Two-Column Structure: Navy Sidebar + Content Canvas */}
      <div className="relative z-10 flex min-h-screen w-full">
        {/* Navigation Sidebar (desktop persistent + mobile drawer) */}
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

        {/* Primary Content Canvas */}
        <div className="flex-1 flex flex-col min-w-0">
          <Header
            onRefresh={handleRefresh}
            isRefreshing={isRefreshing}
            onOpenLoginModal={openLoginModal}
            onOpenMobileMenu={() => setMobileMenuOpen(true)}
            isAdminMode={isPlatformOwner && showAdminConsole}
          />

          <main className="flex-1 overflow-y-auto">
            <Suspense fallback={<LoadingSkeleton rows={6} className="p-6" />}>
              {isPlatformOwner && showAdminConsole ? (
                <PlatformAdminDashboard
                  activeAdminTab={activeAdminTab}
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
                    {renderActiveTab()}
                  </motion.div>
                </AnimatePresence>
              )}
            </Suspense>
          </main>
        </div>
      </div>

      {/* Authentication Modal */}
      <LoginModal isOpen={isLoginModalOpen} onClose={closeLoginModal} />
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <SoundProvider>
      <AuthProvider>
        <CurrencyProvider>
          <DashboardContent />
        </CurrencyProvider>
      </AuthProvider>
    </SoundProvider>
  );
};

export default App;
