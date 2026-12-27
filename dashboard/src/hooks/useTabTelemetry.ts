import { useEffect, useRef } from 'react';
import { apiClient } from '../services/api';

function resolveTabSection(subtab: string): string {
  if (subtab.startsWith('sales-')) return 'sales';
  if (subtab.startsWith('products-')) return 'products';
  if (subtab.startsWith('customers-')) return 'customers';
  if (subtab.startsWith('data-uploads') || subtab.startsWith('data-versions')) return 'data-management';
  if (subtab.startsWith('reports-')) return 'reports';
  if (subtab.startsWith('ml-')) return 'machine-learning';
  if (subtab.startsWith('agent-')) return 'agentic-ai';
  if (subtab.startsWith('admin-')) return 'administration';
  return 'dashboard';
}

/**
 * Fire-and-forget debounced tab-open + dwell telemetry hook.
 * Skips when unauthenticated or inside PlatformAdminDashboard.
 */
export function useTabTelemetry(activeSubTab: string, enabled: boolean): void {
  const prevRef = useRef<{ tab: string; startedAt: number } | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    if (!enabled || !activeSubTab) {
      prevRef.current = null;
      return;
    }

    const now = Date.now();
    const prev = prevRef.current;
    const dwellMs = prev && prev.tab !== activeSubTab ? Math.min(Math.max(now - prev.startedAt, 0), 3_600_000) : 0;
    prevRef.current = { tab: activeSubTab, startedAt: now };

    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
    }

    timerRef.current = window.setTimeout(() => {
      apiClient
        .post('/telemetry/tab-open', {
          tab_key: resolveTabSection(activeSubTab),
          subtab_key: activeSubTab,
          dwell_ms: dwellMs,
        })
        .catch(() => {
          // Silently ignore telemetry errors
        });
    }, 350);

    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, [activeSubTab, enabled]);
}
