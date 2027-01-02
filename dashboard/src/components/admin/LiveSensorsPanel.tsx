import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import { adminOpsApi, FailoverSensorItem } from '../../api/adminUser360';
import { useTheme } from '../../context/ThemeContext';
import { useSound } from '../../context/SoundContext';
import { AnimatedCounter } from '../common/AnimatedCounter';

interface LiveSensorsPanelProps {
  darkTheme?: boolean;
}

const SENSOR_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  api_health: Activity,
  data_freshness: Database,
  auth_security: ShieldCheck,
  revenue_anomaly: TrendingUp,
};

export const LiveSensorsPanel: React.FC<LiveSensorsPanelProps> = ({ darkTheme }) => {
  const { isDark } = useTheme();
  const { playSound } = useSound();
  const dark = darkTheme ?? isDark;

  const [sensors, setSensors] = useState<FailoverSensorItem[]>([]);
  const [checkedAt, setCheckedAt] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [simTarget, setSimTarget] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cardBg = dark
    ? 'bg-slate-900 border-slate-800 text-slate-100'
    : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = dark
    ? 'bg-slate-800/70 border-slate-700 text-slate-200'
    : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = dark ? 'text-slate-400' : 'text-slate-500';
  const headText = dark ? 'text-white' : 'text-slate-900';

  const loadSensors = useCallback(async (simulate?: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminOpsApi.getSensors(simulate || undefined);
      setSensors(Array.isArray(res?.sensors) ? res.sensors : []);
      setCheckedAt(res?.checked_at || null);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load failover sensors.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSensors(simTarget);
  }, [loadSensors, simTarget]);

  const sourceBadge = (activeSource: string) => {
    if (activeSource === 'PRIMARY') {
      return {
        label: 'PRIMARY ACTIVE',
        cls: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30',
        Icon: CheckCircle2,
      };
    }
    if (activeSource === 'BACKUP') {
      return {
        label: 'BACKUP FAILOVER',
        cls: 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30',
        Icon: AlertTriangle,
      };
    }
    return {
      label: 'DUAL FAILURE',
      cls: 'bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30',
      Icon: ShieldAlert,
    };
  };

  return (
    <div className={`p-4 rounded-2xl border space-y-3 min-w-0 overflow-hidden ${cardBg}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <ShieldCheck className="w-4 h-4 text-emerald-500 shrink-0" />
          <h3 className={`text-sm font-bold truncate ${headText}`}>
            Primary + Backup Failover Sensors
          </h3>
          {checkedAt && (
            <span className={`text-[11px] font-mono hidden sm:inline ${mutedText}`}>
              • {new Date(checkedAt).toLocaleTimeString()}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {simTarget && (
            <button
              type="button"
              onClick={() => {
                playSound('click');
                setSimTarget(null);
              }}
              className="px-2.5 py-1 rounded-lg bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30 text-[11px] font-semibold cursor-pointer"
            >
              Restore All Primary
            </button>
          )}
          <button
            type="button"
            disabled={loading}
            onClick={() => {
              playSound('click');
              void loadSensors(simTarget);
            }}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-semibold cursor-pointer disabled:opacity-50 ${subBg}`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Probe</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-500">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 items-stretch">
        {sensors.map((s) => {
          const Icon = SENSOR_ICONS[s.sensor_id] || Activity;
          const badge = sourceBadge(s.active_source);
          const BadgeIcon = badge.Icon;
          const isSimulating = simTarget === s.sensor_id || simTarget === 'all';
          const hasNumericVal = s.value !== null && Number.isFinite(s.value);

          return (
            <div
              key={s.sensor_id}
              className={`p-3.5 rounded-xl border min-w-0 overflow-hidden flex flex-col justify-between h-full ${subBg}`}
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2 min-w-0">
                  <div className="flex items-center gap-2 min-w-0">
                    <Icon className="w-4 h-4 text-[#2855B8] dark:text-sky-400 shrink-0" />
                    <span className={`text-xs font-bold truncate ${headText}`} title={s.name}>
                      {s.name}
                    </span>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[9px] font-bold border shrink-0 ${badge.cls}`}
                  >
                    <BadgeIcon className="w-2.5 h-2.5" />
                    {badge.label}
                  </span>
                </div>

                <div className={`text-lg font-extrabold font-mono tabular-nums truncate ${headText}`}>
                  {hasNumericVal ? (
                    <AnimatedCounter
                      value={s.value as number}
                      decimals={Number.isInteger(s.value) ? 0 : 2}
                      suffix={s.unit ? ` ${s.unit}` : ''}
                    />
                  ) : (
                    '—'
                  )}
                </div>

                <div className={`text-[10px] space-y-0.5 ${mutedText}`}>
                  <div className="truncate" title={s.primary_label}>
                    Primary: <span className="font-mono">{s.primary_label}</span>
                  </div>
                  <div className="truncate" title={s.backup_label}>
                    Backup: <span className="font-mono">{s.backup_label}</span>
                  </div>
                </div>

                {s.failover_reason && (
                  <div
                    className="text-[10px] font-mono text-amber-600 dark:text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-2 py-1 truncate"
                    title={s.failover_reason}
                  >
                    {s.failover_reason}
                  </div>
                )}
              </div>

              <div className="mt-3 pt-2 border-t border-slate-700/20 flex items-center justify-between gap-2">
                <span className={`text-[10px] font-mono font-semibold ${mutedText}`}>
                  Status: {s.status}
                </span>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => {
                    playSound('click');
                    setSimTarget((prev) => (prev === s.sensor_id ? null : s.sensor_id));
                  }}
                  className={`px-2 py-1 rounded-md text-[10px] font-semibold border cursor-pointer disabled:opacity-50 ${
                    isSimulating
                      ? 'bg-amber-500/20 text-amber-600 dark:text-amber-300 border-amber-500/40'
                      : 'bg-white/60 dark:bg-slate-900/70 border-slate-300 dark:border-slate-700 hover:border-[#2855B8]'
                  }`}
                >
                  {isSimulating ? 'Restore Primary' : 'Test Failover'}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
