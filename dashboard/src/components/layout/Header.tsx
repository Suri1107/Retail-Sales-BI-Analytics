import React, { useState } from 'react';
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
  Globe2,
  MapPin,
  Sun,
  Moon,
  Search,
  Maximize2,
  Minimize2,
} from 'lucide-react';
import { AuthModalMode, useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import { useSound } from '../../context/SoundContext';
import { useTheme } from '../../context/ThemeContext';
import { GlobalRegion } from '../../utils/geographyCurrency';

interface HeaderProps {
  onRefresh: () => void;
  isRefreshing?: boolean;
  onOpenLoginModal: (mode?: AuthModalMode) => void;
  onOpenMobileMenu?: () => void;
  isAdminMode?: boolean;
  onOpenCommandPalette?: () => void;
  isPresentationMode?: boolean;
  onTogglePresentationMode?: () => void;
}

const formatRateTimestamp = (iso: string): string => {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return 'Recent';
  return dt.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

export const Header: React.FC<HeaderProps> = ({
  onRefresh,
  isRefreshing = false,
  onOpenLoginModal,
  onOpenMobileMenu,
  isAdminMode = false,
  onOpenCommandPalette,
  isPresentationMode = false,
  onTogglePresentationMode,
}) => {
  const { isAuthenticated, user, tenantId, availableTenants, logout, setTenantId } = useAuth();
  const {
    regions,
    region,
    country,
    availableCountries,
    currencyCode,
    currencySymbol,
    exchangeRate,
    rateTimestamp,
    isLiveRate,
    isRefreshingRates,
    setRegion,
    setCountry,
    refreshRates,
  } = useCurrency();
  const { soundEnabled, toggleSound, playSound } = useSound();
  const { isDark, toggleTheme } = useTheme();
  const shouldReduceMotion = useReducedMotion();

  const [openMenu, setOpenMenu] = useState<'notifications' | 'help' | null>(null);

  return (
    <header className="min-h-16 py-2 px-3 sm:px-5 bg-white dark:bg-[#0F172A] border-b border-[#E5E9F2] dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 sticky top-0 z-20 shadow-sm transition-colors">
      {/* Left: Mobile Menu + Tenant Context + Region -> Country + Currency Badge */}
      <div className="flex flex-wrap items-center gap-2 min-w-0">
        {onOpenMobileMenu && (
          <button
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="md:hidden p-2 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          >
            <Menu className="w-5 h-5" />
          </button>
        )}

        {/* Tenant Context & BI-only Controls (hidden in Admin Console mode) */}
        {!isAdminMode ? (
        <>
        {/* Tenant Context / Private Workspace Pill */}
        {isAuthenticated && user?.tenant_id?.startsWith('WS_') ? (
          <div
            className="flex items-center gap-1.5 bg-emerald-50/70 border border-emerald-200 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-emerald-900 shadow-sm max-w-[190px]"
            title={`Isolated Private Customer Workspace (${user.tenant_id})`}
          >
            <Layers className="w-3.5 h-3.5 text-emerald-600 flex-shrink-0" />
            <span className="truncate font-mono">{user.tenant_id}</span>
          </div>
        ) : (
          <div className="relative flex items-center gap-1.5 bg-[#F8FAFC] hover:bg-[#F1F5F9] border border-[#E2E8F0] px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-700 shadow-sm transition-colors max-w-[160px] sm:max-w-[190px]">
            <Layers className="w-3.5 h-3.5 text-[#2855B8] flex-shrink-0" />
            <select
              aria-label="Select tenant context"
              value={tenantId}
              onChange={(e) => setTenantId(e.target.value)}
              className="bg-transparent text-slate-800 font-semibold focus:outline-none cursor-pointer pr-1 truncate"
            >
              {availableTenants.map((t) => (
                <option key={t.tenant_id} value={t.tenant_id}>
                  {t.tenant_id}
                </option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 pointer-events-none flex-shrink-0" />
          </div>
        )}

        {/* Global Region Selector */}
        <div className="relative flex items-center gap-1.5 bg-[#F8FAFC] hover:bg-[#F1F5F9] border border-[#E2E8F0] px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-700 shadow-sm transition-colors">
          <Globe2 className="w-3.5 h-3.5 text-[#2855B8] flex-shrink-0" />
          <span className="hidden xl:inline text-slate-500 font-normal">Region:</span>
          <select
            aria-label="Select global region"
            value={region}
            onChange={(e) => {
              playSound('click');
              setRegion(e.target.value as GlobalRegion);
            }}
            className="bg-transparent text-slate-800 font-semibold focus:outline-none cursor-pointer pr-1"
          >
            {regions.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
          <ChevronDown className="w-3.5 h-3.5 text-slate-400 pointer-events-none flex-shrink-0" />
        </div>

        {/* Filtered Country Selector (beside Region) */}
        <div className="relative flex items-center gap-1.5 bg-[#F8FAFC] hover:bg-[#F1F5F9] border border-[#E2E8F0] px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-700 shadow-sm transition-colors">
          <MapPin className="w-3.5 h-3.5 text-emerald-600 flex-shrink-0" />
          <span className="hidden xl:inline text-slate-500 font-normal">Country:</span>
          <select
            aria-label="Select country"
            value={country}
            onChange={(e) => {
              playSound('click');
              setCountry(e.target.value);
            }}
            className="bg-transparent text-slate-800 font-semibold focus:outline-none cursor-pointer pr-1 max-w-[145px] truncate"
          >
            {availableCountries.map((c) => (
              <option key={c.country} value={c.country}>
                {c.country} ({c.currencyCode})
              </option>
            ))}
          </select>
          <ChevronDown className="w-3.5 h-3.5 text-slate-400 pointer-events-none flex-shrink-0" />
        </div>

        {/* Live / Cached FX Badge + Timestamp */}
        <div
          className="hidden sm:flex items-center gap-1.5 bg-blue-50/70 border border-blue-200/80 px-2.5 py-1 rounded-lg text-[11px] font-semibold text-[#152747]"
          title={`Base dataset currency GBP converted at 1 GBP = ${exchangeRate.toFixed(4)} ${currencyCode} (${isLiveRate ? 'Live FX feed' : 'Cached FX fallback'}). Updated: ${rateTimestamp}`}
        >
          <span
            className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${
              isLiveRate ? 'bg-emerald-500' : 'bg-amber-500'
            }`}
          />
          <span className="font-mono font-bold text-[#2855B8]">
            {currencySymbol} {currencyCode}
          </span>
          <span className="hidden 2xl:inline text-slate-500 font-normal">
            (1£={exchangeRate >= 10 ? exchangeRate.toFixed(2) : exchangeRate.toFixed(3)})
          </span>
          <span className="hidden lg:inline text-slate-400 font-normal">·</span>
          <span className="hidden lg:inline text-slate-500 font-normal">
            {isLiveRate ? 'Live' : 'Cached'} {formatRateTimestamp(rateTimestamp)}
          </span>
          <button
            type="button"
            onClick={() => {
              playSound('click');
              refreshRates();
            }}
            disabled={isRefreshingRates}
            aria-label="Refresh exchange rates"
            title="Refresh live exchange rates"
            className="p-0.5 rounded hover:bg-blue-100 text-[#2855B8] transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${isRefreshingRates ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {/* RLS Enforced Badge */}
        <div className="hidden 2xl:flex items-center gap-1.5 text-xs font-semibold text-slate-700">
          <CheckCircle2 className="w-4 h-4 text-[#10B981] fill-[#10B981]/15" />
          <span>RLS Enforced</span>
        </div>
        </>
        ) : (
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
            <span className="px-2.5 py-1 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-700 font-bold">
              Admin Operations Console
            </span>
          </div>
        )}
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2">
        {/* Command Palette Trigger (Ctrl+K / Cmd+K) */}
        {onOpenCommandPalette && (
          <button
            type="button"
            onClick={() => {
              playSound('click');
              onOpenCommandPalette();
            }}
            title="Quick Jump Command Palette (Ctrl+K / Cmd+K)"
            className="hidden sm:flex items-center gap-2 px-2.5 py-1.5 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-[#F8FAFC] dark:bg-slate-800/80 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs text-slate-500 dark:text-slate-300 transition-colors cursor-pointer"
          >
            <Search className="w-3.5 h-3.5" />
            <span className="hidden lg:inline">Search...</span>
            <kbd className="px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-[10px] font-mono text-slate-500 dark:text-slate-400">
              ⌘K
            </kbd>
          </button>
        )}

        {/* Dark / Light Theme Switcher */}
        <button
          type="button"
          onClick={() => {
            playSound('click');
            toggleTheme();
          }}
          aria-label={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
          title={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
          className="p-2 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-[#F8FAFC] dark:bg-slate-800/80 text-slate-600 dark:text-amber-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
        >
          {isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>

        {/* Boardroom / Presentation Mode Toggle */}
        {onTogglePresentationMode && (
          <button
            type="button"
            onClick={() => {
              playSound('click');
              onTogglePresentationMode();
            }}
            aria-label={isPresentationMode ? 'Exit Presentation Mode' : 'Enter Presentation Mode'}
            title={isPresentationMode ? 'Exit Presentation Mode (Esc)' : 'Boardroom / Presentation Mode'}
            className="hidden md:inline-flex p-2 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-[#F8FAFC] dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
          >
            {isPresentationMode ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </button>
        )}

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
        <div className="relative">
          <button
            type="button"
            onClick={() => setOpenMenu((m) => (m === 'notifications' ? null : 'notifications'))}
            className="relative p-2 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 transition-colors"
            title="Notifications"
          >
            <Bell className="w-4 h-4" />
            <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#EF4444]" />
          </button>
          {openMenu === 'notifications' && (
            <div className="absolute right-0 mt-2 w-72 bg-white rounded-xl border border-[#E2E8F0] shadow-xl z-40 p-3 text-xs space-y-2">
              <div className="font-bold text-slate-900 flex items-center justify-between">
                <span>Platform Notifications</span>
                <button type="button" onClick={() => setOpenMenu(null)} className="text-slate-400 hover:text-slate-600">
                  Close
                </button>
              </div>
              <div className="p-2 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800">
                Gold summary tables active (`010b` deployed) with tenant-isolated RLS.
              </div>
              <div className="p-2 rounded-lg bg-blue-50 border border-blue-200 text-blue-800">
                Active Workspace: <span className="font-mono font-semibold">{user?.tenant_id || tenantId}</span>
              </div>
            </div>
          )}
        </div>

        {/* Help Circle */}
        <div className="relative">
          <button
            type="button"
            onClick={() => setOpenMenu((m) => (m === 'help' ? null : 'help'))}
            className="p-2 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 transition-colors"
            title="Platform Help & Documentation"
          >
            <HelpCircle className="w-4 h-4" />
          </button>
          {openMenu === 'help' && (
            <div className="absolute right-0 mt-2 w-72 bg-white rounded-xl border border-[#E2E8F0] shadow-xl z-40 p-3 text-xs space-y-1.5 text-slate-600">
              <div className="font-bold text-slate-900 flex items-center justify-between">
                <span>BI Platform Quick Guide</span>
                <button type="button" onClick={() => setOpenMenu(null)} className="text-slate-400 hover:text-slate-600">
                  Close
                </button>
              </div>
              <p>• Use <strong>Region &amp; Country</strong> to convert monetary views dynamically.</p>
              <p>• Use <strong>Executive Overview → Filters &amp; Export</strong> for CSV, XLSX, and PDF downloads.</p>
              <p>• Upload custom CSV/XLSX datasets under <strong>Data Management</strong>.</p>
            </div>
          )}
        </div>

        {/* Sync Data Button (BI mode only) */}
        {!isAdminMode && (
        <button
          onClick={onRefresh}
          disabled={isRefreshing}
          className="flex items-center gap-2 px-2.5 sm:px-3.5 py-1.5 rounded-lg bg-white border border-[#E2E8F0] hover:bg-slate-50 hover:border-slate-300 text-xs font-semibold text-slate-700 shadow-sm transition-all disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-slate-600 ${isRefreshing ? 'animate-spin text-[#2855B8]' : ''}`} />
          <span className="hidden sm:inline">Sync Data</span>
        </button>
        )}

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
              onClick={() => onOpenLoginModal('menu')}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#152747] hover:bg-[#1E3764] text-xs font-semibold text-white shadow-sm transition-all cursor-pointer"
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
