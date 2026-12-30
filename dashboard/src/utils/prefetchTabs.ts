import { SubTabType } from '../types';
import type { AdminConsoleTabId } from '../components/admin/User360Console';

const prefetchedKeys = new Set<string>();

function runOnce(key: string, loader: () => Promise<unknown>): void {
  if (prefetchedKeys.has(key)) return;
  prefetchedKeys.add(key);
  void loader().catch(() => {
    prefetchedKeys.delete(key);
  });
}

export function prefetchBiTab(tab: SubTabType): void {
  if (tab === 'trends') return runOnce('bi:trends', () => import('../components/tabs/TrendsTab'));
  if (tab === 'products') return runOnce('bi:products', () => import('../components/tabs/ProductsTab'));
  if (tab === 'customers') return runOnce('bi:customers', () => import('../components/tabs/CustomersTab'));
  if (tab === 'geography') return runOnce('bi:geography', () => import('../components/tabs/GeographyTab'));
  if (tab === 'cancellations') return runOnce('bi:cancellations', () => import('../components/tabs/CancellationsTab'));
  if (tab === 'data-quality') return runOnce('bi:data-quality', () => import('../components/tabs/DataQualityTab'));
  if (tab === 'growth-lab') return runOnce('bi:growth-lab', () => import('../components/tabs/GrowthLabTab'));
  if (tab.startsWith('sales-')) return runOnce('bi:sales', () => import('../components/views/SalesViews'));
  if (tab.startsWith('products-')) return runOnce('bi:product-views', () => import('../components/views/ProductViews'));
  if (tab.startsWith('customers-')) return runOnce('bi:customer-views', () => import('../components/views/CustomerViews'));
  if (tab.startsWith('data-')) return runOnce('bi:data-mgmt', () => import('../components/views/DataManagementViews'));
  if (tab.startsWith('reports-')) return runOnce('bi:reports', () => import('../components/views/ReportsViews'));
  if (tab.startsWith('ml-')) return runOnce('bi:ml', () => import('../components/views/MachineLearningViews'));
  if (tab.startsWith('agent-')) return runOnce('bi:agent', () => import('../components/views/AgenticAIViews'));
  if (tab.startsWith('admin-')) return runOnce('bi:admin-views', () => import('../components/views/AdminViews'));
}

export function prefetchAdminTab(tab: AdminConsoleTabId): void {
  if (tab === 'sessions-auth') return runOnce('adm:sessions', () => import('../components/admin/SessionsTab'));
  if (tab === 'dataset-vault') return runOnce('adm:vault', () => import('../components/admin/DatasetVaultTab'));
  if (tab === 'bi-output-replay') return runOnce('adm:replay', () => import('../components/admin/BiOutputReplayTab'));
  if (tab === 'activity-analytics') return runOnce('adm:activity', () => import('../components/admin/ActivityAnalyticsTab'));
  if (tab === 'data-quality-alerts') return runOnce('adm:quality', () => import('../components/admin/DataQualityAlertsTab'));
  if (tab === 'system-governance') return runOnce('adm:gov', () => import('../components/admin/SystemGovernanceTab'));
  if (tab === 'api-metrics') return runOnce('adm:metrics', () => import('../components/admin/ApiMetricsTab'));
  if (tab === 'alerts-center') return runOnce('adm:alerts', () => import('../components/admin/AlertsCenterTab'));
  if (tab === 'quotas-access') return runOnce('adm:quotas', () => import('../components/admin/QuotasTab'));
  if (tab === 'announcements') return runOnce('adm:announcements', () => import('../components/admin/AnnouncementsTab'));
  if (tab === 'scheduled-digests') return runOnce('adm:digests', () => import('../components/admin/ScheduledDigestsTab'));
  if (tab === 'data-lineage') return runOnce('adm:lineage', () => import('../components/admin/DataLineageTab'));
}

export function prefetchHighTrafficTabs(): void {
  const schedule = (fn: () => void) => {
    const win = window as unknown as { requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => void };
    if (typeof win.requestIdleCallback === 'function') {
      win.requestIdleCallback(fn, { timeout: 2500 });
    } else {
      window.setTimeout(fn, 1200);
    }
  };
  schedule(() => {
    prefetchBiTab('trends');
    prefetchBiTab('products');
    prefetchBiTab('customers');
    prefetchBiTab('data-uploads');
  });
}
