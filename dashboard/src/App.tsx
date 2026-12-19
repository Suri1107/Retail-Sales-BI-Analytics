import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { SubTabType } from './types';
import { AuthProvider, useAuth } from './context/AuthContext';
import { CurrencyProvider } from './context/CurrencyContext';
import { SoundProvider, useSound } from './context/SoundContext';
import { apiService } from './services/api';
import { AuroraBackground } from './components/common/AuroraBackground';
import { Sidebar } from './components/layout/Sidebar';
import { Header } from './components/layout/Header';
import { LoginModal } from './components/auth/LoginModal';
import { OverviewTab } from './components/tabs/OverviewTab';
import { TrendsTab } from './components/tabs/TrendsTab';
import { ProductsTab } from './components/tabs/ProductsTab';
import { CustomersTab } from './components/tabs/CustomersTab';
import { GeographyTab } from './components/tabs/GeographyTab';
import { CancellationsTab } from './components/tabs/CancellationsTab';
import { DataQualityTab } from './components/tabs/DataQualityTab';
import { SalesViews } from './components/views/SalesViews';
import { ProductViews } from './components/views/ProductViews';
import { CustomerViews } from './components/views/CustomerViews';
import { DataManagementViews } from './components/views/DataManagementViews';
import { ReportsViews } from './components/views/ReportsViews';
import { AdminViews } from './components/views/AdminViews';
import { MachineLearningViews } from './components/views/MachineLearningViews';
import { AgenticAIViews } from './components/views/AgenticAIViews';
import { PlatformAdminDashboard } from './components/views/PlatformAdminDashboard';

const DashboardContent: React.FC = () => {
  const { isAuthenticated, user, isLoginModalOpen, openLoginModal, closeLoginModal } = useAuth();
  const { playSound } = useSound();
  const shouldReduceMotion = useReducedMotion();
  const [activeTab, setActiveTab] = useState<SubTabType>('overview');
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);
  const [showAdminConsole, setShowAdminConsole] = useState<boolean>(false);

  const isPlatformOwner = Boolean(user?.is_platform_owner);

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
        />

        {/* Primary Content Canvas */}
        <div className="flex-1 flex flex-col min-w-0">
          <Header
            onRefresh={handleRefresh}
            isRefreshing={isRefreshing}
            onOpenLoginModal={openLoginModal}
            onOpenMobileMenu={() => setMobileMenuOpen(true)}
          />

          <main className="flex-1 overflow-y-auto">
            {isPlatformOwner && showAdminConsole ? (
              <PlatformAdminDashboard onExitAdmin={() => setShowAdminConsole(false)} />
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
                  {renderActiveTab()}
                </motion.div>
              </AnimatePresence>
            )}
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
