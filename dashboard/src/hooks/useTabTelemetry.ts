import { useEffect, useRef } from 'react';
import { apiClient } from '../services/api';

const API_BASE_URL =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL || '/api/v1';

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

function sendKeepaliveFlush(subtab: string, dwellMs: number): void {
  const token = localStorage.getItem('retail_bi_token');
  if (!token || !subtab || dwellMs <= 0) return;
  try {
    void fetch(`${API_BASE_URL}/telemetry/tab-open`, {
      method: 'POST',
      keepalive: true,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        tab_key: resolveTabSection(subtab),
        subtab_key: subtab,
        dwell_ms: dwellMs,
      }),
    }).catch(() => {});
  } catch {
    // Ignore keepalive errors
  }
}

/**
 * Fire-and-forget debounced (~250ms) tab-open + dwell telemetry hook.
 * Flushes pending dwell_ms on visibilitychange (hidden) and pagehide via keepalive fetch.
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
    const dwellMs =
      prev && prev.tab !== activeSubTab ? Math.min(Math.max(now - prev.startedAt, 0), 3_600_000) : 0;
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
    }, 250);

    const flushPendingDwell = () => {
      const cur = prevRef.current;
      if (!cur) return;
      const elapsed = Math.min(Math.max(Date.now() - cur.startedAt, 0), 3_600_000);
      cur.startedAt = Date.now();
      sendKeepaliveFlush(cur.tab, elapsed);
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === 'hidden') {
        flushPendingDwell();
      }
    };

    document.addEventListener('visibilitychange', onVisibilityChange);
    window.addEventListener('pagehide', flushPendingDwell);

    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
      document.removeEventListener('visibilitychange', onVisibilityChange);
      window.removeEventListener('pagehide', flushPendingDwell);
    };
  }, [activeSubTab, enabled]);
}
