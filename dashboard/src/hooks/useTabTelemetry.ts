import { useEffect, useRef } from 'react';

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

function sendKeepaliveTabEvent(subtab: string, dwellMs: number): void {
  const token = localStorage.getItem('retail_bi_token');
  if (!token || !subtab) return;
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
        dwell_ms: Math.max(0, Math.round(dwellMs)),
      }),
    }).catch(() => {});
  } catch {
    // Ignore keepalive errors
  }
}

/**
 * Immediate (0ms) non-blocking tab-open telemetry hook with 150ms rapid-click deduplication.
 * Flushes pending dwell_ms on visibilitychange (hidden) and pagehide via keepalive fetch.
 */
export function useTabTelemetry(activeSubTab: string, enabled: boolean): void {
  const prevRef = useRef<{ tab: string; startedAt: number } | null>(null);
  const lastSentRef = useRef<{ tab: string; at: number } | null>(null);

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

    const lastSent = lastSentRef.current;
    const isRapidDuplicate = lastSent && lastSent.tab === activeSubTab && now - lastSent.at < 150;
    if (!isRapidDuplicate) {
      lastSentRef.current = { tab: activeSubTab, at: now };
      sendKeepaliveTabEvent(activeSubTab, dwellMs);
    }

    const flushPendingDwell = () => {
      const cur = prevRef.current;
      if (!cur) return;
      const elapsed = Math.min(Math.max(Date.now() - cur.startedAt, 0), 3_600_000);
      if (elapsed <= 0) return;
      cur.startedAt = Date.now();
      sendKeepaliveTabEvent(cur.tab, elapsed);
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === 'hidden') {
        flushPendingDwell();
      }
    };

    document.addEventListener('visibilitychange', onVisibilityChange);
    window.addEventListener('pagehide', flushPendingDwell);

    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange);
      window.removeEventListener('pagehide', flushPendingDwell);
    };
  }, [activeSubTab, enabled]);
}
