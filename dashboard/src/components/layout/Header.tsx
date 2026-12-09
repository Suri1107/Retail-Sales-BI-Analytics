import React from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import {
  Layers,
  ChevronDown,
  CheckCircle2,
  Bell,
  HelpCircle,
  RefreshCw,
  User,
  UserPlus,
  LogOut,
  Volume2,
  VolumeX,
  Menu,
} from 'lucide-react';
import { AuthModalMode, useAuth } from '../../context/AuthContext';
import { useSound } from '../../context/SoundContext';

interface HeaderProps {
  onRefresh: () => void;
  isRefreshing?: boolean;
  onOpenLoginModal: (mode?: AuthModalMode) => void;
  onOpenMobileMenu?: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  onRefresh,
  isRefreshing = false,
  onOpenLoginModal,
  onOpenMobileMenu,
}) => {
  const { isAuthenticated, user, tenantId, logout, setTenantId } = useAuth();
  const { soundEnabled, toggleSound } = useSound();
  const shouldReduceMotion = useReducedMotion();

  return (
    <header className="h-16 px-3 sm:px-6 bg-white border-b border-[#E5E9F2] flex items-center justify-between gap-2 sticky top-0 z-20 shadow-sm">
      {/* Left: Mobile Menu + Context Selector & RLS Enforced Badge */}
      <div className="flex items-center gap-2 sm:gap-4 min-w-0">
        {onOpenMobileMenu && (
          <button
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="md:hidden p-2 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          >
            <Menu className="w-5 h-5" />
          </button>
        )}

        {/* Context Selector Pill */}
        <div className="relative flex items-center gap-1.5 sm:gap-2 bg-[#F8FAFC] hover:bg-[#F1F5F9] border border-[#E2E8F0] px-2.5 sm:px-3.5 py-1.5 rounded-lg text-xs font-semibold text-slate-700 shadow-sm transition-colors max-w-[190px] sm:max-w-none">
          <Layers className="w-3.5 h-3.5 text-[#2855B8] flex-shrink-0" />
          <span className="hidden sm:inline text-slate-500 font-normal">Context:</span>
          <select
            value={tenantId}
            onChange={(e) => setTenantId(e.target.value)}
            className="bg-transparent text-slate-800 font-semibold focus:outline-none cursor-pointer pr-1 truncate"
          >
            <option value="TENANT_DEFAULT">TENANT_DEFAULT (Active)</option>
            <option value="TENANT_EUR">TENANT_EUR (Europe Region)</option>
            <option value="TENANT_US">TENANT_US (North America)</option>
          </select>
          <ChevronDown className="w-3.5 h-3.5 text-slate-400 pointer-events-none flex-shrink-0" />
        </div>

        {/* RLS Enforced Badge */}
        <div className="hidden lg:flex items-center gap-1.5 text-xs font-semibold text-slate-700">
          <CheckCircle2 className="w-4 h-4 text-[#10B981] fill-[#10B981]/15" />
          <span>RLS Enforced</span>
        </div>
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2.5">
        {/* Subtle Sound Toggle */}
        <button
          onClick={toggleSound}
          data-sound="none"
          aria-label={soundEnabled ? 'Mute UI sound effects' : 'Enable UI sound effects'}
          title={soundEnabled ? 'UI Sound Effects: On (click to mute)' : 'UI Sound Effects: Muted (click to enable)'}
          className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs font-semibold transition-all ${
            soundEnabled
              ? 'bg-blue-50/70 border-blue-200 text-[#2855B8] hover:bg-blue-100/70'
              : 'bg-slate-50 border-[#E2E8F0] text-slate-400 hover:text-slate-700 hover:bg-slate-100'
          }`}
        >
          {soundEnabled ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
          <span className="hidden lg:inline">{soundEnabled ? 'Sound On' : 'Muted'}</span>
        </button>

        {/* Notification Bell */}
        <button
          className="relative p-2 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 transition-colors"
          title="Notifications"
        >
          <Bell className="w-4 h-4" />
          <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#EF4444]" />
        </button>

        {/* Help Circle */}
        <button
          className="p-2 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 transition-colors"
          title="Platform Help & Documentation"
        >
          <HelpCircle className="w-4 h-4" />
        </button>

        {/* Sync Data Button */}
        <button
          onClick={onRefresh}
          disabled={isRefreshing}
          className="flex items-center gap-2 px-2.5 sm:px-3.5 py-1.5 rounded-lg bg-white border border-[#E2E8F0] hover:bg-slate-50 hover:border-slate-300 text-xs font-semibold text-slate-700 shadow-sm transition-all disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-slate-600 ${isRefreshing ? 'animate-spin text-[#2855B8]' : ''}`} />
          <span className="hidden sm:inline">Sync Data</span>
        </button>

        {/* Log In / User Profile */}
        {isAuthenticated && user ? (
          <motion.div
            initial={shouldReduceMotion ? false : { opacity: 0, x: 8 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.25 }}
            className="flex items-center gap-3 pl-2 border-l border-slate-200"
          >
            <div className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-lg bg-[#2855B8] flex items-center justify-center text-white text-xs font-bold font-mono">
                {user.email.charAt(0).toUpperCase()}
              </div>
              <div className="hidden md:block text-left">
                <div className="text-xs font-bold text-slate-800 leading-tight max-w-[120px] truncate">
                  {user.email}
                </div>
                <div className="text-[10px] text-slate-400 font-semibold">{user.role}</div>
              </div>
            </div>
            <button
              onClick={logout}
              className="p-1.5 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50 transition-colors"
              title="Log Out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </motion.div>
        ) : (
          <div className="flex items-center gap-2">
            <button
              onClick={() => onOpenLoginModal('login')}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#152747] hover:bg-[#1E3764] text-xs font-semibold text-white shadow-sm transition-all"
            >
              <User className="w-3.5 h-3.5" />
              <span>Log In</span>
            </button>
            <button
              onClick={() => onOpenLoginModal('register')}
              className="hidden sm:flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] hover:bg-slate-50 text-xs font-semibold text-[#2855B8] shadow-sm transition-all"
            >
              <UserPlus className="w-3.5 h-3.5" />
              <span>Create Account</span>
            </button>
          </div>
        )}
      </div>
    </header>
  );
};
