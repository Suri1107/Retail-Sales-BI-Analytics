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
  Building,
  ArrowLeft,
  ShieldAlert,
  KeyRound,
  ChevronRight,
  Database,
  BarChart3,
  FileSearch,
} from 'lucide-react';
import { AuthModalMode, useAuth } from '../../context/AuthContext';
import { PortalRole } from '../../types';
import { useSound } from '../../context/SoundContext';
import { apiService } from '../../services/api';

interface LoginModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const PASSWORD_POLICY_REGEX = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]).{12,}$/;

const ROLE_PORTAL_META: {
  role: PortalRole;
  title: string;
  signupTitle: string;
  desc: string;
  signupNote?: string;
  icon: React.ComponentType<{ className?: string }>;
  accentBox: string;
  cardBorder: string;
}[] = [
  {
    role: 'ADMIN',
    title: 'Sign in as Admin',
    signupTitle: 'Admin',
    desc: 'Platform Owner console (MFA & server-side RBAC)',
    signupNote: 'Requires root admin or active Admin Access Grant',
    icon: ShieldAlert,
    accentBox: 'bg-amber-600 text-white',
    cardBorder: 'border-amber-200/80 bg-amber-50/40 hover:bg-amber-50 hover:border-amber-300',
  },
  {
    role: 'OPERATOR',
    title: 'Sign in as Operator',
    signupTitle: 'Operator',
    desc: 'Upload datasets, run pipelines & manage workspace',
    icon: Database,
    accentBox: 'bg-[#152747] text-white',
    cardBorder: 'border-[#E2E8F0] bg-[#F8FAFC] hover:bg-blue-50/70 hover:border-[#2855B8]/40',
  },
  {
    role: 'ANALYST',
    title: 'Sign in as Analyst',
    signupTitle: 'Analyst',
    desc: 'BI analytics, KPIs, ML predictions & exports',
    icon: BarChart3,
    accentBox: 'bg-[#2855B8] text-white',
    cardBorder: 'border-[#E2E8F0] bg-[#F8FAFC] hover:bg-blue-50/70 hover:border-[#2855B8]/40',
  },
  {
    role: 'AUDITOR',
    title: 'Sign in as Auditor',
    signupTitle: 'Auditor',
    desc: 'Read-only compliance, reconciliation & audit lineage',
    icon: FileSearch,
    accentBox: 'bg-emerald-700 text-white',
    cardBorder: 'border-[#E2E8F0] bg-[#F8FAFC] hover:bg-emerald-50/60 hover:border-emerald-300',
  },
];

export const LoginModal: React.FC<LoginModalProps> = ({ isOpen, onClose }) => {
  const {
    login,
    adminLogin,
    signup,
    error,
    clearError,
    tenantId,
    authModalMode,
    setAuthModalMode,
  } = useAuth();
  const { playSound } = useSound();
  const shouldReduceMotion = useReducedMotion();

  // User Log In fields
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  // Admin Log In + MFA fields
  const [adminEmail, setAdminEmail] = useState('');
  const [adminPassword, setAdminPassword] = useState('');
  const [mfaCode, setMfaCode] = useState('');
  const [mfaRequired, setMfaRequired] = useState(false);

  // Selected role portals for Login & Create Account
  const [selectedLoginRole, setSelectedLoginRole] = useState<Exclude<PortalRole, 'ADMIN'>>('OPERATOR');
  const [selectedSignupRole, setSelectedSignupRole] = useState<PortalRole>('OPERATOR');

  // Create Account fields
  const [fullName, setFullName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const [localError, setLocalError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setLocalError(null);
      apiService
        .getAdminMfaStatus()
        .then((res) => setMfaRequired(Boolean(res?.mfa_required)))
        .catch(() => setMfaRequired(false));
    }
  }, [isOpen]);

  const switchMode = (nextMode: AuthModalMode) => {
    clearError();
    setLocalError(null);
    if (nextMode !== 'login') {
      setSuccessMsg(null);
    }
    playSound('click');
    setAuthModalMode(nextMode);
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (!email.trim() || !password) return;

    setIsSubmitting(true);
    const success = await login(email, password, selectedLoginRole);
    setIsSubmitting(false);

    if (success) {
      playSound('success');
      setPassword('');
      setSuccessMsg(null);
      onClose();
    }
  };

  const handleAdminLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (!adminEmail.trim() || !adminPassword) return;
    if (mfaRequired && !/^\d{6}$/.test(mfaCode.trim())) {
      setLocalError('Please enter your 6-digit MFA authenticator code.');
      return;
    }

    setIsSubmitting(true);
    const success = await adminLogin(adminEmail, adminPassword, mfaCode);
    setIsSubmitting(false);

    if (success) {
      playSound('success');
      setAdminPassword('');
      setMfaCode('');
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
    const result = await signup(
      trimmedName,
      trimmedEmail,
      regPassword,
      confirmPassword,
      'PRIVATE_WORKSPACE',
      selectedSignupRole
    );
    setIsSubmitting(false);

    if (result.ok) {
      playSound('success');
      const createdRole = (result.role || selectedSignupRole) as PortalRole;
      if (createdRole === 'ADMIN') {
        setAdminEmail(result.email || trimmedEmail);
        setAdminPassword('');
      } else {
        setSelectedLoginRole(createdRole);
        setEmail(result.email || trimmedEmail);
        setPassword('');
      }
      setFullName('');
      setRegEmail('');
      setRegPassword('');
      setConfirmPassword('');
      setSuccessMsg(
        `Private workspace ${result.tenantId || ''} created (${createdRole} role). Please sign in below.`
      );
      setAuthModalMode(createdRole === 'ADMIN' ? 'admin' : 'login');
    }
  };

  const handleClose = () => {
    clearError();
    setLocalError(null);
    setSuccessMsg(null);
    onClose();
  };

  const activeError = localError || error;
  const isMenu = authModalMode === 'menu';

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 overflow-y-auto">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={handleClose}
            className="fixed inset-0 bg-[#0F1B33]/60 backdrop-blur-sm"
          />

          <motion.div
            initial={shouldReduceMotion ? false : { scale: 0.94, opacity: 0, y: 18 }}
            animate={{ scale: 1, opacity: 1, y: 0 }}
            exit={shouldReduceMotion ? undefined : { scale: 0.96, opacity: 0, y: 10 }}
            transition={{ type: 'spring', stiffness: 320, damping: 25 }}
            className={`relative w-full ${isMenu || authModalMode === 'register-role' ? 'max-w-lg' : 'max-w-md'} z-10 my-auto`}
          >
            <div className="bg-white rounded-2xl p-6 sm:p-7 border border-[#E5E9F2] shadow-2xl relative">
              {/* Back button when inside a form or role picker */}
              {!isMenu && (
                <button
                  type="button"
                  onClick={() => switchMode(authModalMode === 'register' ? 'register-role' : 'menu')}
                  className="absolute top-4 left-4 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  <span>Back</span>
                </button>
              )}

              {/* Close Button */}
              <button
                onClick={handleClose}
                aria-label="Close authentication modal"
                className="absolute top-4 right-4 p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>

              <AnimatePresence mode="wait">
                {isMenu ? (
                  <motion.div
                    key="auth-menu"
                    initial={shouldReduceMotion ? false : { opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={shouldReduceMotion ? undefined : { opacity: 0, y: -10 }}
                    transition={{ duration: 0.22 }}
                    className="pt-2"
                  >
                    <div className="text-center mb-6">
                      <div className="w-12 h-12 rounded-2xl bg-[#152747] text-white mx-auto mb-3 flex items-center justify-center shadow-md">
                        <ShieldCheck className="w-6 h-6" />
                      </div>
                      <h2 className="text-lg font-bold text-slate-900 tracking-tight">
                        Sign In
                      </h2>
                      <p className="text-xs text-slate-500 mt-1">
                        Select your access portal below
                      </p>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {ROLE_PORTAL_META.map((portal) => {
                        const Icon = portal.icon;
                        return (
                          <motion.button
                            key={portal.role}
                            type="button"
                            whileHover={shouldReduceMotion ? undefined : { y: -2 }}
                            whileTap={shouldReduceMotion ? undefined : { scale: 0.99 }}
                            onClick={() => {
                              if (portal.role === 'ADMIN') {
                                switchMode('admin');
                              } else {
                                setSelectedLoginRole(portal.role);
                                switchMode('login');
                              }
                            }}
                            className={`w-full p-3.5 rounded-xl border text-left transition-all flex items-start justify-between gap-2 group cursor-pointer min-w-0 ${portal.cardBorder}`}
                          >
                            <div className="flex items-start gap-3 min-w-0">
                              <div className={`w-9 h-9 rounded-xl flex items-center justify-center shadow-sm shrink-0 ${portal.accentBox}`}>
                                <Icon className="w-4 h-4" />
                              </div>
                              <div className="min-w-0">
                                <div className="text-xs font-bold text-slate-900 truncate">{portal.title}</div>
                                <div className="text-[11px] text-slate-500 leading-snug mt-0.5">
                                  {portal.desc}
                                </div>
                              </div>
                            </div>
                            <ChevronRight className="w-4 h-4 text-slate-400 shrink-0 mt-1 group-hover:text-slate-700 group-hover:translate-x-0.5 transition-all" />
                          </motion.button>
                        );
                      })}
                    </div>

                    <div className="mt-4 pt-4 border-t border-slate-100 flex items-center justify-center">
                      <button
                        type="button"
                        onClick={() => switchMode('register-role')}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-[#2855B8] hover:text-[#1E4496] hover:bg-blue-50/70 transition-colors cursor-pointer"
                      >
                        <UserPlus className="w-3.5 h-3.5" />
                        <span>Don&apos;t have an account? Create Account</span>
                      </button>
                    </div>
                  </motion.div>
                ) : authModalMode === 'register-role' ? (
                  <motion.div
                    key="auth-register-role"
                    initial={shouldReduceMotion ? false : { opacity: 0, x: 14 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={shouldReduceMotion ? undefined : { opacity: 0, x: -14 }}
                    transition={{ duration: 0.22 }}
                    className="pt-5"
                  >
                    <div className="text-center mb-5">
                      <div className="w-11 h-11 rounded-xl bg-blue-50 border border-blue-100 text-[#2855B8] mx-auto mb-2.5 flex items-center justify-center">
                        <UserPlus className="w-5 h-5" />
                      </div>
                      <h2 className="text-lg font-bold text-slate-900 tracking-tight">
                        Create Account — Choose Role
                      </h2>
                      <p className="text-xs text-slate-500 mt-1">
                        Select the role for your new isolated workspace account
                      </p>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {ROLE_PORTAL_META.map((portal) => {
                        const Icon = portal.icon;
                        return (
                          <motion.button
                            key={portal.role}
                            type="button"
                            whileHover={shouldReduceMotion ? undefined : { y: -2 }}
                            whileTap={shouldReduceMotion ? undefined : { scale: 0.99 }}
                            onClick={() => {
                              setSelectedSignupRole(portal.role);
                              switchMode('register');
                            }}
                            className={`w-full p-3.5 rounded-xl border text-left transition-all flex items-start justify-between gap-2 group cursor-pointer min-w-0 ${portal.cardBorder}`}
                          >
                            <div className="flex items-start gap-3 min-w-0">
                              <div className={`w-9 h-9 rounded-xl flex items-center justify-center shadow-sm shrink-0 ${portal.accentBox}`}>
                                <Icon className="w-4 h-4" />
                              </div>
                              <div className="min-w-0">
                                <div className="text-xs font-bold text-slate-900 truncate">
                                  {portal.signupTitle}
                                </div>
                                <div className="text-[11px] text-slate-500 leading-snug mt-0.5">
                                  {portal.desc}
                                </div>
                                {portal.signupNote && (
                                  <div className="text-[10px] font-semibold text-amber-700 mt-1">
                                    {portal.signupNote}
                                  </div>
                                )}
                              </div>
                            </div>
                            <ChevronRight className="w-4 h-4 text-slate-400 shrink-0 mt-1 group-hover:text-slate-700 group-hover:translate-x-0.5 transition-all" />
                          </motion.button>
                        );
                      })}
                    </div>
                  </motion.div>
                ) : (
                  <motion.div
                    key={`auth-form-${authModalMode}`}
                    initial={shouldReduceMotion ? false : { opacity: 0, x: 14 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={shouldReduceMotion ? undefined : { opacity: 0, x: -14 }}
                    transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
                    className="pt-5"
                  >
                    <div className="text-center mb-5">
                      <div
                        className={`w-11 h-11 rounded-xl border p-2.5 mx-auto mb-2.5 flex items-center justify-center ${
                          authModalMode === 'admin'
                            ? 'bg-amber-50 border-amber-200 text-amber-700'
                            : authModalMode === 'register'
                            ? 'bg-blue-50 border-blue-100 text-[#2855B8]'
                            : 'bg-slate-100 border-slate-200 text-[#152747]'
                        }`}
                      >
                        {authModalMode === 'admin' ? (
                          <ShieldAlert className="w-5 h-5" />
                        ) : authModalMode === 'register' ? (
                          <UserPlus className="w-5 h-5" />
                        ) : (
                          <Lock className="w-5 h-5" />
                        )}
                      </div>
                      <h2 className="text-lg font-bold text-slate-900 tracking-tight">
                        {authModalMode === 'admin'
                          ? 'Platform Owner Authentication'
                          : authModalMode === 'register'
                          ? `Create ${selectedSignupRole} Account`
                          : `Sign in as ${selectedLoginRole.charAt(0) + selectedLoginRole.slice(1).toLowerCase()}`}
                      </h2>
                      <p className="text-xs text-slate-500 mt-1">
                        {authModalMode === 'admin' ? (
                          'Restricted exclusively to authorized Platform Owner accounts'
                        ) : authModalMode === 'register' ? (
                          <>
                            Provisioning isolated workspace with{' '}
                            <span className="font-mono font-semibold text-[#2855B8]">{selectedSignupRole}</span>{' '}
                            role
                          </>
                        ) : (
                          <>
                            <span className="font-mono font-semibold text-[#2855B8]">{selectedLoginRole}</span>{' '}
                            portal for tenant <span className="font-mono font-semibold text-slate-700">{tenantId}</span>
                          </>
                        )}
                      </p>
                    </div>

                    {successMsg && authModalMode === 'login' && (
                      <div className="mb-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200 flex items-start gap-2.5 text-xs text-emerald-700">
                        <CheckCircle2 className="w-4 h-4 flex-shrink-0 mt-0.5 text-emerald-600" />
                        <span>{successMsg}</span>
                      </div>
                    )}

                    {activeError && (
                      <div className="mb-4 p-3 rounded-xl bg-red-50 border border-red-200 flex items-start gap-2.5 text-xs text-red-600">
                        <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                        <span>{activeError}</span>
                      </div>
                    )}

                    {authModalMode === 'login' && (
                      <form onSubmit={handleLoginSubmit} className="space-y-4">
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1.5">User Email</label>
                          <div className="relative">
                            <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="email"
                              required
                              value={email}
                              onChange={(e) => setEmail(e.target.value)}
                              placeholder="name@company.com"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:border-[#2855B8] focus:bg-white transition-all font-medium"
                            />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1.5">Password</label>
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
                            <span>Log In to Workspace</span>
                          )}
                        </button>
                      </form>
                    )}

                    {authModalMode === 'register' && (
                      <form onSubmit={handleRegisterSubmit} className="space-y-3.5">
                        <div className="p-2.5 rounded-xl bg-blue-50/70 border border-blue-200/80 flex items-start gap-2 text-[11px] text-slate-700">
                          <Building className="w-4 h-4 text-[#2855B8] flex-shrink-0 mt-0.5" />
                          <span>
                            Every new customer receives a <strong className="text-slate-900">private isolated workspace</strong>. Region &amp; country only control currency &amp; localization.
                          </span>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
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
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Work Email</label>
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
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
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
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Confirm Password</label>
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
                              <span>Creating Workspace...</span>
                            </>
                          ) : (
                            <span>Create Account</span>
                          )}
                        </button>
                      </form>
                    )}

                    {authModalMode === 'admin' && (
                      <form onSubmit={handleAdminLoginSubmit} className="space-y-4">
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                            Platform Owner Email
                          </label>
                          <div className="relative">
                            <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="email"
                              required
                              value={adminEmail}
                              onChange={(e) => setAdminEmail(e.target.value)}
                              placeholder="owner@retailbi.internal"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:border-amber-600 focus:bg-white transition-all font-medium"
                            />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1.5">Password</label>
                          <div className="relative">
                            <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="password"
                              required
                              value={adminPassword}
                              onChange={(e) => setAdminPassword(e.target.value)}
                              placeholder="••••••••••••"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs focus:outline-none focus:border-amber-600 focus:bg-white transition-all font-medium"
                            />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                            MFA Authenticator Code {mfaRequired ? '(Required)' : '(Optional if enabled)'}
                          </label>
                          <div className="relative">
                            <KeyRound className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                            <input
                              type="text"
                              inputMode="numeric"
                              maxLength={6}
                              required={mfaRequired}
                              value={mfaCode}
                              onChange={(e) => setMfaCode(e.target.value.replace(/\D/g, ''))}
                              placeholder="6-digit TOTP code"
                              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-slate-900 placeholder-slate-400 text-xs font-mono tracking-widest focus:outline-none focus:border-amber-600 focus:bg-white transition-all"
                            />
                          </div>
                        </div>

                        <button
                          type="submit"
                          disabled={isSubmitting}
                          className="w-full mt-2 py-2.5 px-4 rounded-xl font-semibold text-xs text-white bg-amber-600 hover:bg-amber-700 transition-all flex items-center justify-center gap-2 shadow-sm disabled:opacity-60 cursor-pointer"
                        >
                          {isSubmitting ? (
                            <>
                              <Loader2 className="w-4 h-4 animate-spin" />
                              <span>Verifying Platform Owner...</span>
                            </>
                          ) : (
                            <span>Log In as Platform Admin</span>
                          )}
                        </button>
                      </form>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>

              <div className="mt-5 pt-3 border-t border-slate-100 text-center text-[10px] text-slate-400 flex items-center justify-center gap-1.5 font-medium">
                <ShieldCheck className="w-3.5 h-3.5 text-[#10B981]" />
                <span>Argon2id Hashing, MFA &amp; Row-Level Security (RLS) Enforced</span>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};
