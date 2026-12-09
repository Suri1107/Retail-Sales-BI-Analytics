import React from 'react';
import { Lock, ShieldCheck, User, UserPlus } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { AnimatedCard, AnimatedPage } from './MotionPrimitives';

interface AuthRequiredStateProps {
  title?: string;
  description?: string;
  className?: string;
}

export const AuthRequiredState: React.FC<AuthRequiredStateProps> = ({
  title = 'Executive Authentication Required',
  description = 'Access to tenant-scoped Gold analytical views, revenue metrics, and operational health requires an authenticated enterprise session with active Row-Level Security (RLS) context.',
  className = '',
}) => {
  const { openLoginModal, tenantId } = useAuth();

  return (
    <AnimatedPage className={`p-6 max-w-xl mx-auto my-12 ${className}`}>
      <AnimatedCard hoverEffect={false} className="p-8 bg-white text-center flex flex-col items-center justify-center border border-[#E5E9F2] shadow-sm rounded-2xl">
        <div className="w-14 h-14 rounded-2xl bg-blue-50 border border-blue-100 flex items-center justify-center text-[#2855B8] mb-4">
          <Lock className="w-7 h-7" />
        </div>

        <h3 className="text-lg font-bold text-slate-900 tracking-tight mb-2">
          {title}
        </h3>

        <p className="text-xs text-slate-500 max-w-md mb-6 leading-relaxed">
          {description}
        </p>

        <div className="flex flex-wrap items-center justify-center gap-3">
          <button
            onClick={() => openLoginModal('login')}
            className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-[#152747] hover:bg-[#1E3764] text-xs font-semibold text-white shadow-sm transition-all cursor-pointer"
          >
            <User className="w-4 h-4" />
            <span>Log In to Access Analytics</span>
          </button>

          <button
            onClick={() => openLoginModal('register')}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-[#E2E8F0] text-xs font-semibold text-[#2855B8] shadow-sm transition-all cursor-pointer"
          >
            <UserPlus className="w-4 h-4" />
            <span>Create Account</span>
          </button>
        </div>

        <div className="mt-6 pt-4 border-t border-slate-100 flex flex-wrap items-center justify-center gap-3 text-[11px] text-slate-400 font-medium">
          <span className="flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5 text-[#10B981]" />
            <span>RLS Active: {tenantId}</span>
          </span>
          <span>•</span>
          <span>Argon2id + Signed JWT</span>
          <span>•</span>
          <span>Gold Analytical Views</span>
        </div>
      </AnimatedCard>
    </AnimatedPage>
  );
};
