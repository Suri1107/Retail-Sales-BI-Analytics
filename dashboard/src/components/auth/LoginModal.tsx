import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import {
  Lock,
  Mail,
  User as UserIcon,
  UserPlus,
  X,
  AlertCircle,
  CheckCircle2,
  Loader2,
  ShieldCheck,
  LogIn,
  Building,
} from 'lucide-react';
import { AuthModalMode, useAuth } from '../../context/AuthContext';
import { useSound } from '../../context/SoundContext';

interface LoginModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const PASSWORD_POLICY_REGEX = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]).{12,}$/;

export const LoginModal: React.FC<LoginModalProps> = ({ isOpen, onClose }) => {
  const {
    login,
    signup,
    error,
    clearError,
    tenantId,
    availableTenants,
    authModalMode,
    setAuthModalMode,
  } = useAuth();
  const { playSound } = useSound();
  const shouldReduceMotion = useReducedMotion();

  // Log In fields
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  // Create Account fields
  const [fullName, setFullName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [regTenantId, setRegTenantId] = useState(tenantId || 'TENANT_DEFAULT');

  const [localError, setLocalError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setLocalError(null);
      setRegTenantId(tenantId || 'TENANT_DEFAULT');
    }
  }, [isOpen, authModalMode, tenantId]);

  const switchMode = (nextMode: AuthModalMode) => {
    clearError();
    setLocalError(null);
    if (nextMode === 'register') {
      setSuccessMsg(null);
    }
    setAuthModalMode(nextMode);
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (!email.trim() || !password) return;

    setIsSubmitting(true);
    const success = await login(email, password);
    setIsSubmitting(false);

    if (success) {
      playSound('success');
      setPassword('');
      setSuccessMsg(null);
      onClose();
    }
  };

  const handleRegisterSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    setLocalError(null);
    setSuccessMsg(null);

    const trimmedName = fullName.trim();
    const trimmedEmail = regEmail.trim().toLowerCase();

    if (trimmedName.length < 2) {
      setLocalError('Full name must contain at least 2 characters.');
      return;
    }
    if (!trimmedEmail.includes('@')) {
      setLocalError('Please enter a valid email address.');
      return;
    }
    if (!PASSWORD_POLICY_REGEX.test(regPassword)) {
      setLocalError(
        'Password must be at least 12 characters with uppercase, lowercase, number, and special symbol.'
      );
      return;
    }
    if (regPassword !== confirmPassword) {
      setLocalError('Password and Confirm Password do not match.');
      return;
    }

    setIsSubmitting(true);
    const result = await signup(trimmedName, trimmedEmail, regPassword, confirmPassword, regTenantId);
    setIsSubmitting(false);

    if (result.ok) {
      playSound('success');
      setEmail(result.email || trimmedEmail);
      setPassword('');
      setFullName('');
      setRegEmail('');
      setRegPassword('');
      setConfirmPassword('');
      setSuccessMsg(
        `Account created under ${result.tenantId || regTenantId} (${result.role || 'ANALYST'} access). Please log in below to continue.`
      );
      setAuthModalMode('login');
    }
  };

  const handleClose = () => {
    clearError();
    setLocalError(null);
    setSuccessMsg(null);
    onClose();
  };

  const activeError = localError || error;
  const isRegister = authModalMode === 'register';

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 overflow-y-auto">
          {/* Semi-transparent Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={handleClose}
            className="fixed inset-0 bg-[#0F1B33]/60 backdrop-blur-sm"
          />

          {/* Modal Container */}
          <motion.div
            initial={shouldReduceMotion ? false : { scale: 0.94, opacity: 0, y: 18 }}
            animate={{ scale: 1, opacity: 1, y: 0 }}
            exit={shouldReduceMotion ? undefined : { scale: 0.96, opacity: 0, y: 10 }}
            transition={{ type: 'spring', stiffness: 320, damping: 25 }}
            className="relative w-full max-w-md z-10 my-auto"
          >
            <div className="bg-white rounded-2xl p-6 sm:p-7 border border-[#E5E9F2] shadow-2xl relative">
              {/* Close Button */}
              <button
                onClick={handleClose}
                aria-label="Close authentication modal"
                className="absolute top-4 right-4 p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>

              {/* Mode Switcher Pill */}
              <div className="flex items-center justify-center mb-5">
                <div className="inline-flex p-1 rounded-xl bg-[#F1F5F9] border border-[#E2E8F0] text-xs font-semibold">
                  <button
                    type="button"
                    data-sound="toggle"
                    onClick={() => switchMode('login')}
                    className={`flex items-center gap-1.5 px-4 py-1.5 rounded-lg transition-all ${
                      !isRegister
                        ? 'bg-[#152747] text-white shadow-sm'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <LogIn className="w-3.5 h-3.5" />
                    <span>Log In</span>
                  </button>
                  <button
                    type="button"
                    data-sound="toggle"
                    onClick={() => switchMode('register')}
                    className={`flex items-center gap-1.5 px-4 py-1.5 rounded-lg transition-all ${
                      isRegister
                        ? 'bg-[#2855B8] text-white shadow-sm'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <UserPlus className="w-3.5 h-3.5" />
                    <span>Create Account</span>
                  </button>
                </div>
              </div>

              <AnimatePresence mode="wait">
                <motion.div
                  key={authModalMode}
                  initial={shouldReduceMotion ? false : { opacity: 0, x: isRegister ? 12 : -12 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={shouldReduceMotion ? undefined : { opacity: 0, x: isRegister ? -12 : 12 }}
                  transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
                >
                  {/* Title & Subtitle */}
                  <div className="text-center mb-5">
                    <div className="w-11 h-11 rounded-xl bg-blue-50 border border-blue-100 p-2.5 mx-auto mb-2.5 flex items-center justify-center text-[#2855B8]">
                      {isRegister ? <UserPlus className="w-5 h-5" /> : <Lock className="w-5 h-5" />}
                    </div>
                    <h2 className="text-lg font-bold text-slate-900 tracking-tight">
                      {isRegister ? 'Create Analytics Account' : 'Executive Authentication'}
                    </h2>
                    <p className="text-xs text-slate-500 mt-1">
                      {isRegister
                        ? 'Register a standard Analyst account scoped to '
                        : 'Log in to access tenant-scoped Gold analytical views for '}
                      <span className="font-mono font-semibold text-[#2855B8]">
                        {isRegister ? regTenantId : tenantId}
                      </span>
                    </p>
                  </div>

                  {/* Registration Redirect Success Message */}
                  {successMsg && !isRegister && (
                    <div className="mb-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200 flex items-start gap-2.5 text-xs text-emerald-700">
                      <CheckCircle2 className="w-4 h-4 flex-shrink-0 mt-0.5 text-emerald-600" />
                      <span>{successMsg}</span>
                    </div>
                  )}

                  {/* Error Message */}
                  {activeError && (
                    <div className="mb-4 p-3 rounded-xl bg-red-50 border border-red-200 flex items-start gap-2.5 text-xs text-red-600">
                      <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                      <span>{activeError}</span>
                    </div>
                  )}

                  {!isRegister ? (
                    <>
                      {/* Log In Form */}
                      <form onSubmit={handleLoginSubmit} className="space-y-4">
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                            User Email
                          </label>
                          <div className="relative">
                            <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="email"
                              required
                              value={email}
                              onChange={(e) => setEmail(e.target.value)}
                              placeholder="name@retailbi.internal"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:border-[#2855B8] focus:bg-white transition-all font-medium"
                            />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                            Password
                          </label>
                          <div className="relative">
                            <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="password"
                              required
                              value={password}
                              onChange={(e) => setPassword(e.target.value)}
                              placeholder="••••••••••••"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:border-[#2855B8] focus:bg-white transition-all font-medium"
                            />
                          </div>
                        </div>

                        <button
                          type="submit"
                          disabled={isSubmitting}
                          className="w-full mt-2 py-2.5 px-4 rounded-xl font-semibold text-xs text-white bg-[#152747] hover:bg-[#1E3764] transition-all flex items-center justify-center gap-2 shadow-sm disabled:opacity-60 cursor-pointer"
                        >
                          {isSubmitting ? (
                            <>
                              <Loader2 className="w-4 h-4 animate-spin" />
                              <span>Validating Credentials...</span>
                            </>
                          ) : (
                            <span>Log In to Analytics</span>
                          )}
                        </button>
                      </form>

                      {/* Create Account Prompt Below Login Form */}
                      <div className="mt-4 text-center text-xs text-slate-500">
                        New to Retail Sales BI?{' '}
                        <button
                          type="button"
                          data-sound="toggle"
                          onClick={() => switchMode('register')}
                          className="font-semibold text-[#2855B8] hover:underline cursor-pointer"
                        >
                          Create Account
                        </button>
                      </div>
                    </>
                  ) : (
                    <>
                      {/* Create Account Form */}
                      <form onSubmit={handleRegisterSubmit} className="space-y-3.5">
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">
                            Organization / Regional Tenant
                          </label>
                          <div className="relative">
                            <Building className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <select
                              aria-label="Select tenant division"
                              value={regTenantId}
                              onChange={(e) => setRegTenantId(e.target.value)}
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 text-xs focus:outline-none focus:border-[#2855B8] focus:bg-white transition-all font-medium cursor-pointer"
                            >
                              {availableTenants.map((t) => (
                                <option key={t.tenant_id} value={t.tenant_id}>
                                  {t.tenant_id} — {t.region || t.tenant_name}
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">
                            Full Name
                          </label>
                          <div className="relative">
                            <UserIcon className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="text"
                              required
                              minLength={2}
                              value={fullName}
                              onChange={(e) => setFullName(e.target.value)}
                              placeholder="Alex Morgan"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:border-[#2855B8] focus:bg-white transition-all font-medium"
                            />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">
                            Work Email
                          </label>
                          <div className="relative">
                            <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="email"
                              required
                              value={regEmail}
                              onChange={(e) => setRegEmail(e.target.value)}
                              placeholder="alex.morgan@company.com"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:border-[#2855B8] focus:bg-white transition-all font-medium"
                            />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">
                            Password
                          </label>
                          <div className="relative">
                            <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="password"
                              required
                              minLength={12}
                              value={regPassword}
                              onChange={(e) => setRegPassword(e.target.value)}
                              placeholder="Min 12 chars, uppercase, digit & symbol"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:border-[#2855B8] focus:bg-white transition-all font-medium"
                            />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">
                            Confirm Password
                          </label>
                          <div className="relative">
                            <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="password"
                              required
                              minLength={12}
                              value={confirmPassword}
                              onChange={(e) => setConfirmPassword(e.target.value)}
                              placeholder="Re-enter password"
                              className={`w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:bg-white transition-all font-medium ${
                                confirmPassword && regPassword !== confirmPassword
                                  ? 'border-red-300 focus:border-red-500'
                                  : 'border-[#E2E8F0] focus:border-[#2855B8]'
                              }`}
                            />
                          </div>
                        </div>

                        <button
                          type="submit"
                          disabled={isSubmitting}
                          className="w-full mt-2 py-2.5 px-4 rounded-xl font-semibold text-xs text-white bg-[#2855B8] hover:bg-[#1E4496] transition-all flex items-center justify-center gap-2 shadow-sm disabled:opacity-60 cursor-pointer"
                        >
                          {isSubmitting ? (
                            <>
                              <Loader2 className="w-4 h-4 animate-spin" />
                              <span>Creating Account...</span>
                            </>
                          ) : (
                            <span>Create Account</span>
                          )}
                        </button>
                      </form>

                      <div className="mt-4 text-center text-xs text-slate-500">
                        Already have an account?{' '}
                        <button
                          type="button"
                          data-sound="toggle"
                          onClick={() => switchMode('login')}
                          className="font-semibold text-[#152747] hover:underline cursor-pointer"
                        >
                          Log In
                        </button>
                      </div>
                    </>
                  )}
                </motion.div>
              </AnimatePresence>

              <div className="mt-4 pt-3 border-t border-slate-100 text-center text-[10px] text-slate-400 flex items-center justify-center gap-1.5 font-medium">
                <ShieldCheck className="w-3.5 h-3.5 text-[#10B981]" />
                <span>Argon2id Hashing & Row-Level Security (RLS) Enforced</span>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};
