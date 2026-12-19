import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  Bot,
  Send,
  AlertTriangle,
  Lightbulb,
  Workflow,
  History,
  CheckCircle2,
  XCircle,
  ShieldCheck,
  Sparkles,
  RefreshCw,
  Check,
  Clock,
  Info,
  Search,
  MessageSquarePlus,
  Layers,
  Gauge,
} from 'lucide-react';
import {
  AgentAskResponse,
  AgentHistoryItem,
  AgentWorkflowRunResponse,
  AIProviderStatusResponse,
  AIRecommendationItem,
  AnomalyInvestigationResponse,
  AnomalyItem,
  ConversationTurn,
  SubTabType,
  SuggestedBusinessAction,
} from '../../types';
import { apiService } from '../../services/api';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { AnimatedPage, AnimatedCard } from '../common/MotionPrimitives';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';
import { useSound } from '../../context/SoundContext';

interface AgenticAIViewsProps {
  viewType: SubTabType;
  refreshTrigger: number;
}

const SUGGESTED_QUESTIONS = [
  'What is our total net revenue, order volume, and return rate?',
  'Which month had peak net revenue in our active dataset?',
  'Which products generate the highest commercial net revenue?',
  'What does customer segmentation show across our top buyers?',
  'What is the 30-day revenue forecast and trend direction?',
  'Are there any unusual sales spikes, drops, or SKU refund anomalies?',
];

export const AgenticAIViews: React.FC<AgenticAIViewsProps> = ({ viewType, refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading, user } = useAuth();
  const { formatCurrency } = useCurrency();
  const { playSound } = useSound();

  const formatEvidenceDisplay = (raw: string): string => {
    const match = raw.trim().match(/^(-?)\s*[£$]\s*([\d,]+(?:\.\d+)?)$/);
    if (!match) return raw;
    const numeric = Number(match[2].replace(/,/g, ''));
    if (!Number.isFinite(numeric)) return raw;
    const signed = match[1] === '-' ? -numeric : numeric;
    return formatCurrency(signed);
  };
  const shouldReduceMotion = useReducedMotion();
  const canApprove = user?.role === 'ADMIN' || user?.role === 'TENANT_ADMIN' || user?.role === 'ANALYST';

  const [activeSubTab, setActiveSubTab] = useState<string>(() => {
    if (viewType === 'agent-anomalies') return 'anomalies';
    if (viewType === 'agent-recommendations') return 'recommendations';
    if (viewType === 'agent-workflows') return 'workflows';
    if (viewType === 'agent-history') return 'history';
    return 'assistant';
  });

  useEffect(() => {
    if (viewType === 'agent-anomalies') setActiveSubTab('anomalies');
    else if (viewType === 'agent-recommendations') setActiveSubTab('recommendations');
    else if (viewType === 'agent-workflows') setActiveSubTab('workflows');
    else if (viewType === 'agent-history') setActiveSubTab('history');
    else setActiveSubTab('assistant');
  }, [viewType]);

  // Chat / Assistant states (Milestone 14 Multi-Turn Context)
  const [question, setQuestion] = useState<string>('');
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [conversationTurns, setConversationTurns] = useState<ConversationTurn[]>([]);
  const [chatHistory, setChatHistory] = useState<AgentAskResponse[]>([]);
  const [askBusy, setAskBusy] = useState<boolean>(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [providerStatus, setProviderStatus] = useState<AIProviderStatusResponse | null>(null);

  // Anomaly states + Root-Cause Investigation
  const [anomalies, setAnomalies] = useState<AnomalyItem[]>([]);
  const [suppressedCount, setSuppressedCount] = useState<number>(0);
  const [analysisPeriod, setAnalysisPeriod] = useState<string | null>(null);
  const [showAcknowledged, setShowAcknowledged] = useState<boolean>(false);
  const [investigatingFp, setInvestigatingFp] = useState<string | null>(null);
  const [investigations, setInvestigations] = useState<Record<string, AnomalyInvestigationResponse>>({});

  // Recommendations states
  const [recommendations, setRecommendations] = useState<AIRecommendationItem[]>([]);
  const [providerMode, setProviderMode] = useState<string>('DETERMINISTIC_ANALYTICAL_ENGINE');

  // Workflow & Human Approval states
  const [workflowObjective, setWorkflowObjective] = useState<string>(
    'Evaluate recent sales anomalies, active ML segments, and propose advisory retention actions'
  );
  const [workflowScope, setWorkflowScope] = useState<
    'AUTO' | 'EXECUTIVE_SUMMARY' | 'ANOMALY_AUDIT' | 'RETENTION_STRATEGY' | 'MERCHANDISING_STRATEGY'
  >('AUTO');
  const [workflowBusy, setWorkflowBusy] = useState<boolean>(false);
  const [latestWorkflow, setLatestWorkflow] = useState<AgentWorkflowRunResponse | null>(null);
  const [reviewNotes, setReviewNotes] = useState<string>('');
  const [decisionMsg, setDecisionMsg] = useState<string | null>(null);

  // Audit History
  const [agentHistory, setAgentHistory] = useState<AgentHistoryItem[]>([]);
  const [loading, setLoading] = useState<boolean>(false);

  const loadTabData = async (subTab = activeSubTab) => {
    if (!isAuthenticated) return;
    setLoading(true);
    try {
      if (subTab === 'assistant') {
        const provRes = await apiService.getAIProviderStatus().catch(() => null);
        if (provRes) {
          setProviderStatus(provRes);
          setProviderMode(provRes.active_provider_mode);
        }
      } else if (subTab === 'anomalies') {
        const anomRes = await apiService.getBusinessAnomalies(showAcknowledged).catch(() => null);
        if (anomRes) {
          setAnomalies(anomRes.anomalies);
          setSuppressedCount(anomRes.suppressed_duplicates_count);
          setAnalysisPeriod(anomRes.analysis_period);
        }
      } else if (subTab === 'recommendations') {
        const recRes = await apiService.getAIRecommendations().catch(() => null);
        if (recRes) {
          setRecommendations(recRes.recommendations);
          setProviderMode(recRes.provider_mode);
        }
      } else if (subTab === 'workflows' || subTab === 'history') {
        const histRes = await apiService.getAgentHistory(40).catch(() => null);
        if (histRes) setAgentHistory(histRes.items);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) loadTabData(activeSubTab);
  }, [isAuthenticated, refreshTrigger, showAcknowledged, activeSubTab]);

  const handleAsk = async (qOverride?: string) => {
    const q = (qOverride ?? question).trim();
    if (q.length < 3 || askBusy) return;
    setAskBusy(true);
    setAskError(null);
    try {
      const resp = await apiService.askBIAssistant(q, true, conversationId, conversationTurns);
      if (resp.conversation_id) setConversationId(resp.conversation_id);
      setConversationTurns((prev) => [
        ...prev.slice(-8),
        { role: 'user', content: q },
        { role: 'assistant', content: resp.answer.slice(0, 400) },
      ]);
      setChatHistory((prev) => [resp, ...prev]);
      if (!qOverride) setQuestion('');
      apiService.getAgentHistory(40).then((h) => setAgentHistory(h.items)).catch(() => {});
    } catch (err: any) {
      setAskError(err.response?.data?.detail || err.message || 'Failed to query Agentic BI Assistant.');
    } finally {
      setAskBusy(false);
    }
  };

  const handleNewConversation = () => {
    setConversationId(undefined);
    setConversationTurns([]);
    setChatHistory([]);
    setAskError(null);
  };

  const handleStageActionAsWorkflow = (action: SuggestedBusinessAction) => {
    setWorkflowObjective(`${action.title} — ${action.rationale}`);
    setWorkflowScope(action.recommended_workflow_scope);
    setActiveSubTab('workflows');
  };

  const handleInvestigateAnomaly = async (fp: string) => {
    setInvestigatingFp(fp);
    try {
      const res = await apiService.investigateAnomaly(fp);
      setInvestigations((prev) => ({ ...prev, [fp]: res }));
    } finally {
      setInvestigatingFp(null);
    }
  };

  const handleAcknowledge = async (fp: string) => {
    try {
      await apiService.acknowledgeAnomaly(fp);
      const updated = await apiService.getBusinessAnomalies(showAcknowledged);
      setAnomalies(updated.anomalies);
      setSuppressedCount(updated.suppressed_duplicates_count);
    } catch {
      // Ignore transient UI error
    }
  };

  const handleRunWorkflow = async () => {
    if (workflowObjective.trim().length < 3 || workflowBusy) return;
    setWorkflowBusy(true);
    setDecisionMsg(null);
    try {
      const wf = await apiService.runAgenticWorkflow(workflowObjective.trim(), workflowScope, true, true);
      setLatestWorkflow(wf);
      setProviderMode(wf.provider_mode);
      const hist = await apiService.getAgentHistory(40);
      setAgentHistory(hist.items);
    } catch (err: any) {
      setDecisionMsg(err.response?.data?.detail || err.message || 'Workflow execution failed.');
    } finally {
      setWorkflowBusy(false);
    }
  };

  const handleDecision = async (runId: string, decision: 'APPROVED' | 'REJECTED') => {
    try {
      const res = await apiService.decideAgentWorkflow(runId, decision, reviewNotes);
      setLatestWorkflow((prev) =>
        prev && prev.run_id === runId
          ? { ...prev, status: decision, reviewer_user_id: res.reviewer_user_id, reviewer_notes: reviewNotes || null, reviewed_at: res.reviewed_at }
          : prev
      );
      setDecisionMsg(`Workflow ${runId} recorded as ${decision} by human reviewer.`);
      playSound('success');
      setReviewNotes('');
      const hist = await apiService.getAgentHistory(40);
      setAgentHistory(hist.items);
    } catch (err: any) {
      setDecisionMsg(err.response?.data?.detail || err.message || 'Failed to submit decision.');
    }
  };

  if (authLoading) {
    return <LoadingSkeleton rows={5} className="p-6" />;
  }

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Agentic AI Intelligence Layer Requires Log-In"
        description="Log in to access tenant-isolated natural-language BI Q&A, anomaly detection, ML advisory recommendations, and human-approved workflows."
      />
    );
  }

  return (
    <AnimatedPage className="p-6 space-y-6 max-w-[1600px] mx-auto text-slate-800">
      {/* Header + Sub-Navigation */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <Bot className="w-5 h-5 text-[#2855B8]" />
            <span>Agentic AI Intelligence Layer</span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Evidence-grounded BI assistant, statistical anomaly detection, ML recommendations, and human-in-the-loop workflows
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 bg-white p-1.5 rounded-xl border border-[#E5E9F2] shadow-sm text-xs font-semibold">
          {[
            { id: 'assistant', label: 'AI Assistant' },
            { id: 'anomalies', label: `Anomalies (${anomalies.length})` },
            { id: 'recommendations', label: `Recommendations (${recommendations.length})` },
            { id: 'workflows', label: 'Workflow & Approval' },
            { id: 'history', label: `History (${agentHistory.length})` },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveSubTab(t.id)}
              className={`px-3 py-1.5 rounded-lg transition-all ${
                activeSubTab === t.id ? 'bg-[#2855B8] text-white shadow-sm' : 'text-slate-600 hover:bg-slate-50'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* Mandatory Advisory & Provider Transparency Banner */}
      <div className="p-3.5 rounded-xl bg-gradient-to-r from-indigo-50 via-blue-50 to-teal-50 border border-blue-200/80 text-xs text-slate-800 flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <ShieldCheck className="w-4 h-4 text-[#2855B8] mt-0.5 flex-shrink-0" />
          <div>
            <div className="font-bold text-slate-900 flex items-center gap-2 flex-wrap">
              <span>Advisory-Only Human-in-the-Loop Governance</span>
              <span className="px-2 py-0.5 rounded-full bg-white border border-blue-200 text-[#2855B8] text-[10px] font-mono">
                {providerMode}
                {providerStatus?.active_model_id ? ` • ${providerStatus.active_model_id}` : ''}
              </span>
            </div>
            <p className="text-[11px] text-slate-600 mt-0.5">
              All insights are grounded strictly in live tenant Gold views and registered ML models. No autonomous business or database mutations occur without explicit human approval.
            </p>
          </div>
        </div>
        {analysisPeriod && (
          <span className="hidden md:inline-block px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-[10px] font-mono text-slate-600 flex-shrink-0">
            {analysisPeriod}
          </span>
        )}
      </div>

      {/* TAB 1: AI BUSINESS INTELLIGENCE ASSISTANT */}
      <AnimatePresence mode="wait">
      <motion.div
        key={activeSubTab}
        initial={shouldReduceMotion ? false : { opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        exit={shouldReduceMotion ? undefined : { opacity: 0, y: -6 }}
        transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
      >
      {activeSubTab === 'assistant' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-4">
            <div className="bi-card p-5 bg-white space-y-3">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-[#25B8BA]" />
                  <span>Context-Aware Conversational BI Assistant</span>
                </h3>
                <div className="flex items-center gap-2">
                  {conversationId && (
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-mono">
                      Thread: {conversationId} ({conversationTurns.length / 2} turns)
                    </span>
                  )}
                  {(conversationId || chatHistory.length > 0) && (
                    <button
                      onClick={handleNewConversation}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-[11px] font-semibold text-slate-700"
                    >
                      <MessageSquarePlus className="w-3 h-3" />
                      <span>New Thread</span>
                    </button>
                  )}
                </div>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleAsk()}
                  placeholder="Ask about net revenue, peak month, top SKUs, RFM segments, forecasts, or anomalies..."
                  className="flex-1 px-3.5 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-[#2855B8]/30"
                />
                <button
                  onClick={() => handleAsk()}
                  disabled={askBusy || question.trim().length < 3}
                  className="px-4 py-2 rounded-xl bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
                >
                  {askBusy ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                  <span>{askBusy ? 'Analyzing...' : 'Ask BI'}</span>
                </button>
              </div>
              {askError && (
                <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{askError}</div>
              )}
            </div>

            {chatHistory.length === 0 ? (
              <div className="bi-card p-8 bg-white text-center text-xs text-slate-500">
                Select a suggested business question or ask your own question to retrieve live numerical evidence from `retail_sales_db`.
              </div>
            ) : (
              <div className="space-y-4">
                {chatHistory.map((item, idx) => (
                  <AnimatedCard key={`${idx}-${item.question.slice(0, 24)}`} hoverEffect={false} className="p-5 bg-white space-y-3">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <span className="font-bold text-xs text-slate-900">Q: {item.question}</span>
                      <div className="flex items-center gap-1.5">
                        <span className="px-2 py-0.5 rounded bg-blue-50 text-[#2855B8] text-[10px] font-mono font-semibold">
                          {item.detected_intent}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-mono">
                          {item.provider_mode}
                        </span>
                      </div>
                    </div>
                    <p className="text-xs text-slate-700 leading-relaxed bg-slate-50 p-3 rounded-xl border border-slate-100">
                      {item.answer}
                    </p>
                    {item.evidence_metrics.length > 0 && (
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                        {item.evidence_metrics.map((ev, eIdx) => (
                          <div key={eIdx} className="p-2.5 rounded-lg border border-[#E5E9F2] bg-white">
                            <div className="text-[10px] text-slate-500">{ev.label}</div>
                            <div className="text-xs font-bold font-mono text-slate-900 mt-0.5">{formatEvidenceDisplay(ev.value)}</div>
                            <div className="text-[9px] font-mono text-slate-400 mt-0.5">{ev.source}</div>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Milestone 14: Multi-Step Reasoning Trace, ML Explainability, Suggested Actions & Evaluation */}
                    {item.reasoning_steps && item.reasoning_steps.length > 0 && (
                      <div className="p-2.5 rounded-lg bg-slate-50/80 border border-slate-100 space-y-1">
                        <div className="text-[10px] font-bold text-slate-600 uppercase tracking-wider flex items-center gap-1">
                          <Layers className="w-3 h-3 text-[#2855B8]" /> Multi-Step Reasoning Trace
                        </div>
                        {item.reasoning_steps.map((rs, rIdx) => (
                          <div key={rIdx} className="text-[11px] text-slate-600 font-mono">
                            {rs}
                          </div>
                        ))}
                      </div>
                    )}

                    {item.explainable_insights && item.explainable_insights.length > 0 && (
                      <div className="space-y-2">
                        {item.explainable_insights.map((ins, iIdx) => (
                          <div key={iIdx} className="p-2.5 rounded-lg bg-indigo-50/50 border border-indigo-100 text-[11px] space-y-1">
                            <div className="flex items-center justify-between flex-wrap gap-1">
                              <span className="font-bold text-indigo-900">
                                ML Explainability: {ins.model_name} ({ins.model_version_id})
                              </span>
                              <span className="px-1.5 py-0.5 rounded bg-white border border-indigo-200 text-[10px] font-mono text-indigo-700">
                                {ins.is_heuristic ? 'Heuristic' : 'Trained'}
                                {ins.confidence_score !== null ? ` • Conf ${(ins.confidence_score * 100).toFixed(0)}%` : ''}
                              </span>
                            </div>
                            <div className="text-slate-700">{ins.summary}</div>
                            {ins.key_drivers.length > 0 && (
                              <div className="text-[10px] text-slate-600">Drivers: {ins.key_drivers.join(' | ')}</div>
                            )}
                            <div className="text-[10px] text-amber-700">Limitation: {ins.limitation}</div>
                          </div>
                        ))}
                      </div>
                    )}

                    {item.suggested_actions && item.suggested_actions.length > 0 && (
                      <div className="space-y-1.5">
                        {item.suggested_actions.map((act) => (
                          <div key={act.action_id} className="p-2.5 rounded-lg bg-emerald-50/60 border border-emerald-200 flex items-center justify-between gap-2 flex-wrap">
                            <div className="text-[11px]">
                              <span className="font-bold text-emerald-900">{act.title}</span>
                              <div className="text-slate-600">{act.rationale}</div>
                            </div>
                            <button
                              onClick={() => handleStageActionAsWorkflow(act)}
                              className="px-2.5 py-1 rounded-lg bg-[#152747] hover:bg-[#1E3764] text-white text-[11px] font-semibold flex-shrink-0"
                            >
                              Stage for Approval
                            </button>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="text-[10px] text-slate-400 flex items-center justify-between flex-wrap gap-2">
                      <span className="flex items-center gap-2 flex-wrap">
                        <span>{item.provider_disclaimer}</span>
                        {item.evaluation && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-blue-50 text-[#2855B8] border border-blue-100 font-mono">
                            <Gauge className="w-3 h-3" />
                            Grounding {(item.evaluation.grounding_score * 100).toFixed(0)}% • {item.evaluation.eval_status} • {item.evaluation.total_latency_ms}ms
                          </span>
                        )}
                      </span>
                      {item.analysis_period && <span className="font-mono">Period: {item.analysis_period}</span>}
                    </div>
                  </AnimatedCard>
                ))}
              </div>
            )}
          </div>

          {/* Suggested Analytical Questions & Quick Summary */}
          <div className="space-y-4">
            <div className="bi-card p-5 bg-white space-y-3">
              <h3 className="text-xs font-bold text-slate-900 uppercase tracking-wider">Suggested Questions</h3>
              <div className="space-y-2">
                {SUGGESTED_QUESTIONS.map((sq, idx) => (
                  <button
                    key={idx}
                    onClick={() => handleAsk(sq)}
                    disabled={askBusy}
                    className="w-full text-left p-2.5 rounded-xl border border-slate-200 hover:border-[#2855B8] hover:bg-blue-50/40 text-xs text-slate-700 transition-colors"
                  >
                    {sq}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: INTELLIGENT ANOMALY DETECTION */}
      {activeSubTab === 'anomalies' && (
        <div className="space-y-4">
          <div className="bi-card p-4 bg-white flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-slate-600">
              Showing <span className="font-bold text-slate-900">{anomalies.length}</span> active anomalies
              {suppressedCount > 0 && ` (${suppressedCount} acknowledged duplicates suppressed)`}.
            </div>
            <div className="flex items-center gap-3 text-xs">
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={showAcknowledged}
                  onChange={(e) => setShowAcknowledged(e.target.checked)}
                />
                <span>Include acknowledged</span>
              </label>
              <button
                onClick={() => void loadTabData()}
                disabled={loading}
                className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 font-semibold flex items-center gap-1 disabled:opacity-60"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Rescan
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {anomalies.map((a) => (
              <AnimatedCard key={a.fingerprint} className="p-4 bg-white space-y-2.5 border-l-4 border-l-amber-500">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <AlertTriangle className={`w-4 h-4 ${a.severity === 'HIGH' ? 'text-red-500' : 'text-amber-500'}`} />
                    <span className="text-xs font-bold text-slate-900">{a.title}</span>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold font-mono ${
                      a.severity === 'HIGH' ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-700'
                    }`}
                  >
                    {a.severity}
                  </span>
                </div>
                <p className="text-xs text-slate-600 leading-relaxed">{a.explanation}</p>
                <div className="flex items-center justify-between pt-2 border-t border-slate-100 text-[11px] flex-wrap gap-2">
                  <span className="font-mono text-slate-500">
                    Observed: {a.observed_value.toLocaleString()} | Baseline: {a.baseline_value.toLocaleString()} | Z={a.deviation_score}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => handleInvestigateAnomaly(a.fingerprint)}
                      disabled={investigatingFp === a.fingerprint}
                      className="px-2.5 py-1 rounded bg-blue-50 hover:bg-blue-100 text-[#2855B8] font-semibold flex items-center gap-1 border border-blue-200 disabled:opacity-50"
                    >
                      <Search className="w-3 h-3" />
                      <span>{investigatingFp === a.fingerprint ? 'Investigating...' : 'Investigate Root Cause'}</span>
                    </button>
                    {!a.acknowledged ? (
                      <button
                        onClick={() => handleAcknowledge(a.fingerprint)}
                        className="px-2.5 py-1 rounded bg-slate-100 hover:bg-emerald-50 text-slate-700 hover:text-emerald-700 font-semibold flex items-center gap-1"
                      >
                        <Check className="w-3 h-3" /> Acknowledge
                      </button>
                    ) : (
                      <span className="text-emerald-600 font-semibold">Acknowledged</span>
                    )}
                  </div>
                </div>
                {investigations[a.fingerprint] && (
                  <div className="mt-2 p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                    <div className="flex items-center justify-between flex-wrap gap-1">
                      <span className="font-bold text-slate-900">Root-Cause Investigation</span>
                      <span className="font-mono text-[10px] text-[#2855B8] bg-white px-2 py-0.5 rounded border border-blue-100">
                        {investigations[a.fingerprint].provider_mode}
                        {investigations[a.fingerprint].evaluation
                          ? ` • Grounding ${(investigations[a.fingerprint].evaluation!.grounding_score * 100).toFixed(0)}%`
                          : ''}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-700 leading-relaxed">
                      {investigations[a.fingerprint].root_cause_narrative}
                    </p>
                    <div className="space-y-1.5">
                      {investigations[a.fingerprint].hypotheses.map((h, hIdx) => (
                        <div key={hIdx} className="p-2 rounded-lg bg-white border border-slate-200 text-[11px]">
                          <div className="flex items-center justify-between font-semibold text-slate-800">
                            <span>{h.driver}</span>
                            <span className="font-mono text-[10px] text-amber-700">{h.confidence}</span>
                          </div>
                          <div className="text-slate-600 mt-0.5">{h.impact_summary}</div>
                          <div className="font-mono text-[10px] text-slate-400 mt-0.5">{h.supporting_metric}</div>
                        </div>
                      ))}
                    </div>
                    {investigations[a.fingerprint].recommended_actions.map((act) => (
                      <div key={act.action_id} className="flex items-center justify-between gap-2 pt-1">
                        <span className="text-[11px] font-semibold text-emerald-800">{act.title}</span>
                        <button
                          onClick={() => handleStageActionAsWorkflow(act)}
                          className="px-2 py-1 rounded bg-[#152747] text-white text-[10px] font-semibold flex-shrink-0"
                        >
                          Stage Workflow
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </AnimatedCard>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: AI RECOMMENDATION ENGINE */}
      {activeSubTab === 'recommendations' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {recommendations.map((rec) => (
            <AnimatedCard key={rec.recommendation_id} className="p-5 bg-white space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Lightbulb className="w-4 h-4 text-[#2855B8]" />
                  <h4 className="text-sm font-bold text-slate-900">{rec.title}</h4>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${rec.priority === 'HIGH' ? 'bg-red-50 text-red-700' : 'bg-blue-50 text-[#2855B8]'}`}>
                    {rec.priority}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-mono">
                    {rec.confidence_level}
                  </span>
                </div>
              </div>
              <p className="text-xs text-slate-700">{rec.summary}</p>
              <div className="text-[11px] text-slate-600 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                <span className="font-semibold text-slate-800">Reasoning: </span>
                {rec.reasoning}
              </div>
              <div className="flex flex-wrap gap-2">
                {rec.supporting_evidence.map((ev, i) => (
                  <span key={i} className="px-2 py-1 rounded bg-white border border-slate-200 text-[10px] font-mono text-slate-700">
                    {ev.label}: <strong>{ev.value}</strong>
                  </span>
                ))}
              </div>
              <div className="text-[10px] text-slate-400 flex items-center justify-between pt-2 border-t border-slate-100">
                <span className="flex items-center gap-1"><Info className="w-3 h-3" /> {rec.outcome_disclaimer}</span>
                {rec.source_model_version_id && (
                  <span className="font-mono text-[#2855B8]">{rec.source_model_version_id}</span>
                )}
              </div>
            </AnimatedCard>
          ))}
        </div>
      )}

      {/* TAB 4: CONTROLLED 8-STEP WORKFLOW & HUMAN APPROVAL */}
      {activeSubTab === 'workflows' && (
        <div className="space-y-6">
          <div className="bi-card p-5 bg-white space-y-4">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Workflow className="w-4 h-4 text-[#2855B8]" />
              <span>Execute Controlled 8-Step Agentic Workflow</span>
            </h3>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                value={workflowObjective}
                onChange={(e) => setWorkflowObjective(e.target.value)}
                className="flex-1 px-3.5 py-2 rounded-xl border border-slate-200 text-xs"
              />
              <select
                value={workflowScope}
                onChange={(e) => setWorkflowScope(e.target.value as any)}
                className="px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white font-semibold"
              >
                <option value="AUTO">Auto Intent Routing</option>
                <option value="EXECUTIVE_SUMMARY">Executive Summary</option>
                <option value="ANOMALY_AUDIT">Anomaly Audit</option>
                <option value="RETENTION_STRATEGY">Retention Strategy</option>
                <option value="MERCHANDISING_STRATEGY">Merchandising Strategy</option>
              </select>
              <button
                onClick={handleRunWorkflow}
                disabled={workflowBusy}
                className="px-4 py-2 rounded-xl bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
              >
                {workflowBusy ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Workflow className="w-3.5 h-3.5" />}
                <span>{workflowBusy ? 'Running 8 Steps...' : 'Run Agent Workflow'}</span>
              </button>
            </div>
            {decisionMsg && (
              <div className="p-2.5 rounded-lg bg-blue-50 border border-blue-200 text-xs text-blue-900">{decisionMsg}</div>
            )}
          </div>

          {latestWorkflow && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Step Execution Timeline */}
              <div className="bi-card p-5 bg-white space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-900">Execution Trace ({latestWorkflow.run_id})</span>
                  <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200 text-[10px] font-bold">
                    {latestWorkflow.status}
                  </span>
                </div>
                <div className="space-y-2">
                  {latestWorkflow.steps.map((s) => (
                    <div key={s.step_number} className="p-2.5 rounded-lg border border-slate-100 bg-slate-50 flex items-center justify-between text-xs">
                      <div>
                        <span className="font-mono font-bold text-[#2855B8] mr-2">[{s.step_number}/8]</span>
                        <span className="font-semibold text-slate-800">{s.step_name}</span>
                        <div className="text-[11px] text-slate-500 mt-0.5">{s.detail}</div>
                      </div>
                      <span className="font-mono text-[10px] text-emerald-700 font-semibold">{s.status} ({s.duration_ms}ms)</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Human Approval Review Panel */}
              <div className="bi-card p-5 bg-white space-y-4">
                <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider">Human-in-the-Loop Approval Gate</h4>
                <p className="text-xs text-slate-700 bg-slate-50 p-3 rounded-xl border border-slate-100">
                  {latestWorkflow.executive_explanation}
                </p>
                {canApprove && latestWorkflow.status === 'PENDING_REVIEW' ? (
                  <div className="space-y-3 pt-2 border-t border-slate-100">
                    <input
                      type="text"
                      value={reviewNotes}
                      onChange={(e) => setReviewNotes(e.target.value)}
                      placeholder="Optional human reviewer sign-off notes..."
                      className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
                    />
                    <div className="flex gap-2">
                      <button
                        onClick={() => handleDecision(latestWorkflow.run_id, 'APPROVED')}
                        className="flex-1 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Approve Advisory Plan
                      </button>
                      <button
                        onClick={() => handleDecision(latestWorkflow.run_id, 'REJECTED')}
                        className="flex-1 py-2 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5"
                      >
                        <XCircle className="w-3.5 h-3.5" /> Reject Plan
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 font-semibold">
                    Final Human Decision: {latestWorkflow.status} {latestWorkflow.reviewer_notes ? `— ${latestWorkflow.reviewer_notes}` : ''}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 5: AGENT EXECUTION & APPROVAL AUDIT HISTORY */}
      {activeSubTab === 'history' && (
        <div className="bi-card p-0 overflow-hidden bg-white">
          <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
            <span className="text-xs font-bold text-slate-900 flex items-center gap-2">
              <History className="w-4 h-4 text-[#25B8BA]" />
              <span>Persisted Agent Execution & Approval Audit Log ({agentHistory.length} events)</span>
            </span>
          </div>
          <div className="overflow-x-auto max-h-[460px]">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                <tr>
                  <th className="py-2.5 px-4">ID / Action</th>
                  <th className="py-2.5 px-4">Query / Objective</th>
                  <th className="py-2.5 px-4">Intent</th>
                  <th className="py-2.5 px-4">Approval Status</th>
                  <th className="py-2.5 px-4">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {agentHistory.map((h) => (
                  <tr key={h.activity_id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-4 font-mono text-[11px] font-bold text-[#2855B8]">
                      {h.run_id || `#${h.activity_id}`} <div className="text-[10px] text-slate-400 font-normal">{h.action_type}</div>
                    </td>
                    <td className="py-2.5 px-4 max-w-md truncate">{h.objective_or_question}</td>
                    <td className="py-2.5 px-4 font-mono text-[11px]">{h.detected_intent || '—'}</td>
                    <td className="py-2.5 px-4">
                      {h.approval_status ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-semibold">
                          <Clock className="w-3 h-3" /> {h.approval_status}
                        </span>
                      ) : (
                        <span className="text-slate-400 text-[11px]">Advisory</span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 text-slate-500 text-[11px]">{h.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      </motion.div>
      </AnimatePresence>
    </AnimatedPage>
  );
};
