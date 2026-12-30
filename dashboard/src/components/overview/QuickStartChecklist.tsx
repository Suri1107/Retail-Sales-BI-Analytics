import React, { useEffect, useState } from 'react';
import { ArrowRight, CheckCircle2, Database, Sparkles, UploadCloud, X } from 'lucide-react';
import { SubTabType } from '../../types';

interface QuickStartChecklistProps {
  tenantId: string;
  hasData: boolean;
  onNavigate?: (tab: SubTabType) => void;
}

export const QuickStartChecklist: React.FC<QuickStartChecklistProps> = ({
  tenantId,
  hasData,
  onNavigate,
}) => {
  const storageKey = `retail_bi_onboarding_dismissed_${tenantId || 'TENANT_DEFAULT'}`;
  const [dismissed, setDismissed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(storageKey) === '1';
    } catch {
      return false;
    }
  });

  useEffect(() => {
    try {
      setDismissed(localStorage.getItem(storageKey) === '1');
    } catch {
      setDismissed(false);
    }
  }, [storageKey]);

  const handleDismiss = () => {
    setDismissed(true);
    try {
      localStorage.setItem(storageKey, '1');
    } catch {
      // Ignore storage restrictions
    }
  };

  if (dismissed || hasData) return null;

  const steps: {
    step: number;
    title: string;
    desc: string;
    tab: SubTabType;
    icon: React.ComponentType<{ className?: string }>;
  }[] = [
    {
      step: 1,
      title: 'Upload your retail CSV/XLSX',
      desc: 'Drop your transactional file into your isolated private workspace.',
      tab: 'data-uploads',
      icon: UploadCloud,
    },
    {
      step: 2,
      title: 'Process & activate dataset',
      desc: 'Stage through Medallion Silver & Gold views in one click.',
      tab: 'data-versions',
      icon: Database,
    },
    {
      step: 3,
      title: 'Explore Growth Lab & AI',
      desc: 'Simulate pricing levers, build bundles, and ask the AI BI Agent.',
      tab: 'growth-lab',
      icon: Sparkles,
    },
  ];

  return (
    <div className="rounded-2xl border border-[#DCE5F7] dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-xs relative">
      <button
        type="button"
        onClick={handleDismiss}
        aria-label="Dismiss quick-start checklist"
        className="absolute top-3.5 right-3.5 p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
      >
        <X className="w-4 h-4" />
      </button>

      <div className="flex items-center gap-2 mb-3">
        <CheckCircle2 className="w-4 h-4 text-[#2855B8] dark:text-blue-400" />
        <h3 className="text-sm font-bold text-slate-900 dark:text-white">
          Welcome! Quick-Start Workspace Checklist
        </h3>
        <span className="text-[11px] font-mono text-slate-400">({tenantId})</span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {steps.map((s) => {
          const Icon = s.icon;
          return (
            <button
              key={s.step}
              type="button"
              onClick={() => onNavigate?.(s.tab)}
              className="p-3.5 rounded-xl border border-[#E2E8F0] dark:border-slate-800 bg-[#F8FAFC] dark:bg-slate-800/60 hover:bg-blue-50/70 dark:hover:bg-slate-800 text-left transition-all flex items-start justify-between gap-2 group cursor-pointer min-w-0"
            >
              <div className="flex items-start gap-2.5 min-w-0">
                <div className="w-7 h-7 rounded-lg bg-[#2855B8]/10 text-[#2855B8] dark:text-blue-400 flex items-center justify-center shrink-0 mt-0.5">
                  <Icon className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-bold text-slate-900 dark:text-white">
                    {s.step}. {s.title}
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 leading-snug">
                    {s.desc}
                  </div>
                </div>
              </div>
              <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-[#2855B8] shrink-0 mt-1 transition-transform group-hover:translate-x-0.5" />
            </button>
          );
        })}
      </div>
    </div>
  );
};
