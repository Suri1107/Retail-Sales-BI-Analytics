import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  Brain,
  TrendingUp,
  Users,
  Target,
  Sparkles,
  AlertCircle,
  Search,
  ArrowUpRight,
  ArrowDownRight,
  ChevronRight,
  ShieldAlert,
  Cpu,
  History,
  CheckCircle2,
  Play,
  RefreshCw,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import {
  CustomerSegmentationResponse,
  SalesForecastResponse,
  PurchasePredictionResponse,
  ProductRecommendationResponse,
  MLModelRegistryItem,
  MLPredictionHistoryItem,
  MLTrainRequest,
  SubTabType,
} from '../../types';
import { ProductThumbnail } from '../products/ProductThumbnail';
import { apiService } from '../../services/api';
import { AnimatedCounter } from '../common/AnimatedCounter';
import {
  AnimatedPage,
  AnimatedCard,
  AnimatedChartContainer,
  AnimatedProgressBar,
} from '../common/MotionPrimitives';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';
import { useCurrency } from '../../context/CurrencyContext';

interface MachineLearningViewsProps {
  viewType: SubTabType;
  refreshTrigger: number;
}

const SEGMENT_COLORS: Record<string, string> = {
  Champions: '#10B981',
  'Loyal Customers': '#2855B8',
  'Potential Loyalists': '#25B8BA',
  'At Risk': '#F59E0B',
  Hibernating: '#8B5CF6',
  Lost: '#EF4444',
};

const PRESET_CUSTOMERS = [12346, 12748, 14911, 17841, 14646];
const PRESET_PRODUCTS = ['22423', '85123A', 'POST', '20725', '22197'];

export const MachineLearningViews: React.FC<MachineLearningViewsProps> = ({ viewType, refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading, user } = useAuth();
  const {
    currencySymbol,
    locale,
    countryConfig,
    convertAmount,
    formatCurrency,
    formatCompactCurrency,
  } = useCurrency();
  const shouldReduceMotion = useReducedMotion();
  const canTrainModels =
    user?.role === 'ADMIN' ||
    user?.role === 'TENANT_ADMIN' ||
    user?.role === 'DATA_ENGINEER' ||
    (user?.role === 'OPERATOR' && (user?.tenant_id || '').startsWith('WS_'));

  // Active view tab state (if navigating inside ML hub)
  const [activeSubTab, setActiveSubTab] = useState<string>(() => {
    if (viewType === 'ml-forecast') return 'forecast';
    if (viewType === 'ml-segmentation') return 'segmentation';
    if (viewType === 'ml-propensity') return 'propensity';
    if (viewType === 'ml-recommendations') return 'recommendations';
    if (viewType === 'ml-registry') return 'registry';
    return 'overview';
  });

  // Model Registry & Prediction History states (Milestone 11)
  const [modelsList, setModelsList] = useState<MLModelRegistryItem[]>([]);
  const [predHistory, setPredHistory] = useState<MLPredictionHistoryItem[]>([]);
  const [trainModelName, setTrainModelName] = useState<MLTrainRequest['model_name']>('CUSTOMER_SEGMENTATION');
  const [trainingBusy, setTrainingBusy] = useState<boolean>(false);
  const [registryMsg, setRegistryMsg] = useState<string | null>(null);

  // Data states
  const [segmentation, setSegmentation] = useState<CustomerSegmentationResponse | null>(null);
  const [forecast, setForecast] = useState<SalesForecastResponse | null>(null);
  const [forecastHorizon, setForecastHorizon] = useState<number>(30);
  const [recommendations, setRecommendations] = useState<ProductRecommendationResponse | null>(null);

  // Propensity interactive prediction state
  const [targetCustomerId, setTargetCustomerId] = useState<number>(12748);
  const [prediction, setPrediction] = useState<PurchasePredictionResponse | null>(null);
  const [predictionLoading, setPredictionLoading] = useState<boolean>(false);
  const [predictionError, setPredictionError] = useState<string | null>(null);

  // Recommendations interactive state
  const [targetStockCode, setTargetStockCode] = useState<string>('22423');

  // Customer search filter for segmentation table
  const [customerSearch, setCustomerSearch] = useState<string>('');

  // Page level states
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (viewType === 'ml-forecast') setActiveSubTab('forecast');
    else if (viewType === 'ml-segmentation') setActiveSubTab('segmentation');
    else if (viewType === 'ml-propensity') setActiveSubTab('propensity');
    else if (viewType === 'ml-recommendations') setActiveSubTab('recommendations');
    else if (viewType === 'ml-registry') setActiveSubTab('registry');
    else setActiveSubTab('overview');
  }, [viewType]);

  // Fetch only the endpoints needed for the active ML sub-tab (avoid eager 6-API fan-out)
  const fetchMLData = async (subTab = activeSubTab) => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);

    try {
      if (subTab === 'overview') {
        const [segResp, fcResp, mdlResp] = await Promise.all([
          apiService.getSegmentation(50).catch(() => null),
          apiService.getForecast(forecastHorizon).catch(() => null),
          apiService.getMLModels().catch(() => ({ items: [], total_count: 0 })),
        ]);
        if (segResp) setSegmentation(segResp);
        if (fcResp) setForecast(fcResp);
        if (mdlResp) setModelsList(mdlResp.items);
      } else if (subTab === 'forecast') {
        const fcResp = await apiService.getForecast(forecastHorizon);
        setForecast(fcResp);
      } else if (subTab === 'segmentation') {
        const segResp = await apiService.getSegmentation(50);
        setSegmentation(segResp);
      } else if (subTab === 'propensity') {
        if (targetCustomerId) {
          const p = await apiService.getPurchasePrediction(targetCustomerId).catch(() => null);
          if (p) setPrediction(p);
        }
      } else if (subTab === 'recommendations') {
        const recResp = await apiService.getRecommendations(targetStockCode, undefined, 6);
        setRecommendations(recResp);
      } else if (subTab === 'registry') {
        const [mdlResp, histResp] = await Promise.all([
          apiService.getMLModels().catch(() => ({ items: [], total_count: 0 })),
          apiService.getMLPredictionHistory(50).catch(() => ({ items: [], total_count: 0 })),
        ]);
        if (mdlResp) setModelsList(mdlResp.items);
        if (histResp) setPredHistory(histResp.items);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load machine learning analytics.');
    } finally {
      setLoading(false);
    }
  };

  const handleTrainModel = async () => {
    setTrainingBusy(true);
    setRegistryMsg(null);
    try {
      const res = await apiService.trainMLModel({
        model_name: trainModelName,
        activate: false,
        random_seed: 42,
        n_clusters: 5,
      });
      setRegistryMsg(res.message);
      await fetchMLData();
    } catch (err: any) {
      setRegistryMsg(err.response?.data?.detail || err.message || 'Model training failed.');
    } finally {
      setTrainingBusy(false);
    }
  };

  const handleActivateModel = async (modelVersionId: string) => {
    setRegistryMsg(null);
    try {
      const activated = await apiService.activateMLModel(modelVersionId);
      setRegistryMsg(`Activated ${activated.model_name} (${activated.version_tag}).`);
      await fetchMLData();
    } catch (err: any) {
      setRegistryMsg(err.response?.data?.detail || err.message || 'Activation failed.');
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchMLData(activeSubTab);
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger, forecastHorizon, activeSubTab]);

  // Handle customer prediction lookup
  const handlePredictCustomer = async (cid: number) => {
    setPredictionLoading(true);
    setPredictionError(null);
    try {
      const res = await apiService.getPurchasePrediction(cid);
      setPrediction(res);
      setTargetCustomerId(cid);
    } catch (err: any) {
      setPredictionError(err.response?.data?.detail || `Customer ${cid} not found or has insufficient transactions.`);
    } finally {
      setPredictionLoading(false);
    }
  };

  // Handle recommendation SKU lookup
  const handleQueryRecommendations = async (code: string) => {
    setTargetStockCode(code);
    try {
      const res = await apiService.getRecommendations(code, undefined, 6);
      setRecommendations(res);
    } catch (err: any) {
      console.error('Failed to query recommendations:', err);
    }
  };

  if (authLoading) return <LoadingSkeleton rows={6} className="p-6" />;
  if (isAuthenticated && loading && !segmentation && !forecast && !recommendations && modelsList.length === 0 && !prediction) {
    return <LoadingSkeleton rows={6} className="p-6" />;
  }

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Machine Learning Analytics Authentication Required"
        description="Please log in to inspect customer behavioral segmentation, time-series revenue forecasts, purchase propensity, and product affinity recommendations."
      />
    );
  }

  if (error) return <div className="p-6"><ErrorState title="ML Analytics Error" message={error} onRetry={fetchMLData} /></div>;

  // Pie chart data for segmentation
  const segmentPieData = segmentation
    ? Object.entries(segmentation.summary.segment_counts).map(([name, value]) => ({
        name,
        value,
        color: SEGMENT_COLORS[name] || '#94A3B8',
      }))
    : [];

  // Filtered segmentation items
  const filteredSegments = (segmentation?.items || []).filter((item) =>
    customerSearch ? String(item.customer_id).includes(customerSearch) || item.segment_label.toLowerCase().includes(customerSearch.toLowerCase()) : true
  );

  return (
    <AnimatedPage className="p-6 space-y-6 max-w-[1600px] mx-auto text-slate-800">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <Brain className="w-5 h-5 text-[#2855B8]" />
            <span>Machine Learning & Predictive Intelligence</span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Predictive customer behavior, time-series sales forecasting, churn risk detection, and affinity recommendations
          </p>
        </div>

        {/* Navigation Tabs */}
        <div className="flex items-center gap-1 p-1 bg-white border border-[#E2E8F0] rounded-xl shadow-sm overflow-x-auto text-xs font-semibold">
          {[
            { id: 'overview', label: 'ML Hub' },
            { id: 'forecast', label: 'Sales Forecast' },
            { id: 'segmentation', label: 'Segmentation' },
            { id: 'propensity', label: 'Purchase & Churn' },
            { id: 'recommendations', label: 'Recommendations' },
            { id: 'registry', label: 'Models & History' },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveSubTab(tab.id)}
              className={`px-3 py-1.5 rounded-lg transition-all ${
                activeSubTab === tab.id
                  ? 'bg-[#2855B8] text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* MODEL RUNTIME NOTICE BANNER (Heuristic vs Trained Registry State) */}
      {(() => {
        const activeModels = modelsList.filter((m) => m.is_active);
        const activeTrained = activeModels.filter((m) => !m.is_heuristic);
        const allTrained = activeModels.length > 0 && activeTrained.length === activeModels.length;

        if (allTrained) {
          return (
            <div className="p-4 rounded-xl bg-gradient-to-r from-emerald-50 to-teal-50 border border-emerald-200/80 text-xs text-emerald-900 flex items-start gap-3 shadow-sm">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 flex-shrink-0" />
              <div className="space-y-1">
                <span className="font-bold text-emerald-900 flex items-center gap-1.5 flex-wrap">
                  <span>Persisted Trained Models Active</span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] uppercase font-mono font-bold tracking-wider">
                    Registry-Backed • Reproducible Artifacts
                  </span>
                </span>
                <p className="text-emerald-800 text-[11px] leading-relaxed">
                  All ML domains are currently served by active trained model versions:{' '}
                  {activeTrained.map((m) => `${m.model_name} (${m.version_tag} / ${m.algorithm})`).join(', ')}. Predictions are logged with their source `model_version_id`.
                </p>
              </div>
            </div>
          );
        }

        return (
          <div className="p-4 rounded-xl bg-gradient-to-r from-amber-50 to-orange-50 border border-amber-200/80 text-xs text-amber-900 flex items-start gap-3 shadow-sm">
            <ShieldAlert className="w-4 h-4 text-amber-600 mt-0.5 flex-shrink-0" />
            <div className="space-y-0.5">
              <span className="font-bold text-amber-900 flex items-center gap-1.5 flex-wrap">
                <span>Preliminary Heuristic Calculations</span>
                <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[10px] uppercase font-mono font-bold tracking-wider">
                  {activeTrained.length > 0 ? 'Mixed Heuristic + Trained' : 'Rule-Calibrated • Baseline'}
                </span>
              </span>
              <p className="text-amber-800 text-[11px] leading-relaxed">
                {activeTrained.length > 0
                  ? `Trained registry models active for ${activeTrained.map((m) => `${m.model_name} (${m.version_tag})`).join(', ')}. Remaining domains use statistical rule-based feature heuristics derived from active Silver transactions. Train & activate all models in the Model Registry tab.`
                  : 'Current predictive metrics, confidence intervals, and affinity scores are generated using statistical rule-based feature heuristics derived from active Silver transactions. Use the Model Registry & History tab to train, persist, and activate reproducible ML model artifacts.'}
              </p>
            </div>
          </div>
        );
      })()}

      {/* OVERVIEW / HUB VIEW */}
      <AnimatePresence mode="wait">
      <motion.div
        key={activeSubTab}
        initial={shouldReduceMotion ? false : { opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        exit={shouldReduceMotion ? undefined : { opacity: 0, y: -6 }}
        transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
      >
      {activeSubTab === 'overview' && (
        <div className="space-y-6">
          {/* Top 4 Domain KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* KPI 1: Customer Segmentation */}
            <AnimatedCard
              onClick={() => setActiveSubTab('segmentation')}
              className="p-4 hover:border-[#2855B8] cursor-pointer transition-all hover:shadow-md group"
            >
              <div className="flex items-center justify-between">
                <div className="w-9 h-9 rounded-xl bg-blue-50 flex items-center justify-center text-[#2855B8] group-hover:bg-[#2855B8] group-hover:text-white transition-colors">
                  <Users className="w-4 h-4" />
                </div>
                <ChevronRight className="w-4 h-4 text-slate-400 group-hover:text-[#2855B8] group-hover:translate-x-0.5 transition-all" />
              </div>
              <div className="mt-3">
                <span className="text-xs font-semibold text-slate-500">Segmented Customers</span>
                <div className="text-xl font-bold font-mono text-slate-900 mt-0.5">
                  <AnimatedCounter value={segmentation?.summary.total_customers_segmented || 0} decimals={0} />
                </div>
                <div className="text-[11px] text-[#10B981] font-semibold mt-1">
                  {segmentation?.summary.segment_counts['Champions'] || 0} Champions Identified
                </div>
              </div>
            </AnimatedCard>

            {/* KPI 2: Sales Forecast Horizon */}
            <AnimatedCard
              onClick={() => setActiveSubTab('forecast')}
              className="p-4 hover:border-[#25B8BA] cursor-pointer transition-all hover:shadow-md group"
            >
              <div className="flex items-center justify-between">
                <div className="w-9 h-9 rounded-xl bg-teal-50 flex items-center justify-center text-[#25B8BA] group-hover:bg-[#25B8BA] group-hover:text-white transition-colors">
                  <TrendingUp className="w-4 h-4" />
                </div>
                <ChevronRight className="w-4 h-4 text-slate-400 group-hover:text-[#25B8BA] group-hover:translate-x-0.5 transition-all" />
              </div>
              <div className="mt-3">
                <span className="text-xs font-semibold text-slate-500">Revenue Forecast Trend</span>
                <div className="text-xl font-bold font-mono text-slate-900 mt-0.5 flex items-center gap-1.5">
                  <span>{forecast?.trend_direction || 'STABLE'}</span>
                  {forecast?.trend_direction === 'GROWTH' ? (
                    <ArrowUpRight className="w-4 h-4 text-emerald-600" />
                  ) : (
                    <ArrowDownRight className="w-4 h-4 text-amber-600" />
                  )}
                </div>
                <div className="text-[11px] text-slate-500 mt-1">
                  Daily Baseline:{' '}
                  <AnimatedCounter
                    value={convertAmount(forecast?.historical_baseline_daily_avg || 0)}
                    prefix={currencySymbol}
                    decimals={0}
                    locale={locale}
                  />
                </div>
              </div>
            </AnimatedCard>

            {/* KPI 3: Purchase Propensity */}
            <AnimatedCard
              onClick={() => setActiveSubTab('propensity')}
              className="p-4 hover:border-[#8B5CF6] cursor-pointer transition-all hover:shadow-md group"
            >
              <div className="flex items-center justify-between">
                <div className="w-9 h-9 rounded-xl bg-purple-50 flex items-center justify-center text-[#8B5CF6] group-hover:bg-[#8B5CF6] group-hover:text-white transition-colors">
                  <Target className="w-4 h-4" />
                </div>
                <ChevronRight className="w-4 h-4 text-slate-400 group-hover:text-[#8B5CF6] group-hover:translate-x-0.5 transition-all" />
              </div>
              <div className="mt-3">
                <span className="text-xs font-semibold text-slate-500">Sample Repeat Propensity</span>
                <div className="text-xl font-bold font-mono text-slate-900 mt-0.5">
                  {prediction ? (
                    <AnimatedCounter
                      value={prediction.purchase_propensity_score * 100}
                      suffix="%"
                      decimals={1}
                    />
                  ) : (
                    '--'
                  )}
                </div>
                <div className="text-[11px] text-purple-700 font-semibold mt-1">
                  Tier: {prediction?.risk_tier || 'N/A'} (Cust #{targetCustomerId})
                </div>
              </div>
            </AnimatedCard>

            {/* KPI 4: Catalog Recommendations */}
            <AnimatedCard
              onClick={() => setActiveSubTab('recommendations')}
              className="p-4 hover:border-[#F59E0B] cursor-pointer transition-all hover:shadow-md group"
            >
              <div className="flex items-center justify-between">
                <div className="w-9 h-9 rounded-xl bg-amber-50 flex items-center justify-center text-[#F59E0B] group-hover:bg-[#F59E0B] group-hover:text-white transition-colors">
                  <Sparkles className="w-4 h-4" />
                </div>
                <ChevronRight className="w-4 h-4 text-slate-400 group-hover:text-[#F59E0B] group-hover:translate-x-0.5 transition-all" />
              </div>
              <div className="mt-3">
                <span className="text-xs font-semibold text-slate-500">Active Affinity Pairs</span>
                <div className="text-xl font-bold font-mono text-slate-900 mt-0.5">
                  <AnimatedCounter value={recommendations?.total_recommendations || 0} suffix=" Products" decimals={0} />
                </div>
                <div className="text-[11px] text-amber-700 font-semibold mt-1">
                  Query SKU: {targetStockCode}
                </div>
              </div>
            </AnimatedCard>
          </div>

          {/* Quick Hub Grid: Forecast Preview & Customer Propensity Meter */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Forecast Preview Chart */}
            <AnimatedCard hoverEffect={false} className="p-5 bg-white space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <TrendingUp className="w-4 h-4 text-[#2855B8]" />
                  <span>30-Day Revenue Projection (Confidence Interval)</span>
                </h3>
                <button
                  onClick={() => setActiveSubTab('forecast')}
                  className="text-xs text-[#2855B8] font-semibold hover:underline flex items-center gap-1"
                >
                  <span>Explore Forecast</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="h-[260px] w-full">
                <AnimatedChartContainer>
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={forecast?.forecast_points || []} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="predictedRevGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#2855B8" stopOpacity={0.3} />
                          <stop offset="95%" stopColor="#2855B8" stopOpacity={0.0} />
                        </linearGradient>
                        <linearGradient id="boundsGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#25B8BA" stopOpacity={0.15} />
                          <stop offset="95%" stopColor="#25B8BA" stopOpacity={0.02} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#F1F5F9" />
                      <XAxis dataKey="forecast_date" tick={{ fontSize: 10, fill: '#94A3B8' }} tickLine={false} />
                      <YAxis
                        tick={{ fontSize: 10, fill: '#94A3B8' }}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(v) => formatCompactCurrency(Number(v))}
                      />
                      <Tooltip
                        formatter={(val: any) => [formatCurrency(Number(val)), 'Revenue']}
                        labelFormatter={(label) => `Projected Date: ${label}`}
                      />
                      <Area
                        type="monotone"
                        dataKey="upper_bound"
                        stroke="#94A3B8"
                        strokeDasharray="2 2"
                        fill="none"
                        isAnimationActive={!shouldReduceMotion}
                        animationBegin={0}
                        animationDuration={900}
                        animationEasing="ease-out"
                      />
                      <Area
                        type="monotone"
                        dataKey="lower_bound"
                        stroke="#94A3B8"
                        strokeDasharray="2 2"
                        fill="none"
                        isAnimationActive={!shouldReduceMotion}
                        animationBegin={180}
                        animationDuration={900}
                        animationEasing="ease-out"
                      />
                      <Area
                        type="monotone"
                        dataKey="predicted_revenue"
                        stroke="#2855B8"
                        strokeWidth={2.5}
                        fill="url(#predictedRevGrad)"
                        activeDot={{ r: 6, fill: '#2855B8', stroke: '#FFFFFF', strokeWidth: 2 }}
                        isAnimationActive={!shouldReduceMotion}
                        animationBegin={320}
                        animationDuration={1100}
                        animationEasing="ease-out"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </AnimatedChartContainer>
              </div>
            </AnimatedCard>

            {/* Segment Distribution Preview */}
            <AnimatedCard hoverEffect={false} className="p-5 bg-white space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <Users className="w-4 h-4 text-[#10B981]" />
                  <span>Customer Behavioral RFM Segments</span>
                </h3>
                <button
                  onClick={() => setActiveSubTab('segmentation')}
                  className="text-xs text-[#2855B8] font-semibold hover:underline flex items-center gap-1"
                >
                  <span>View All Segments</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="flex flex-col sm:flex-row items-center gap-4 h-[260px]">
                <div className="w-full sm:w-1/2 h-full">
                  <AnimatedChartContainer>
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={segmentPieData}
                          cx="50%"
                          cy="50%"
                          innerRadius={50}
                          outerRadius={80}
                          paddingAngle={3}
                          dataKey="value"
                          isAnimationActive={!shouldReduceMotion}
                          animationBegin={180}
                          animationDuration={1000}
                          animationEasing="ease-out"
                        >
                          {segmentPieData.map((entry, index) => (
                            <Cell key={`cell-${index}`} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip formatter={(v: any) => [v, 'Customers']} />
                      </PieChart>
                    </ResponsiveContainer>
                  </AnimatedChartContainer>
                </div>

                <div className="w-full sm:w-1/2 space-y-2 text-xs">
                  {segmentPieData.map((seg) => (
                    <div key={seg.name} className="flex items-center justify-between p-1.5 rounded-lg bg-slate-50 border border-slate-100">
                      <div className="flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: seg.color }} />
                        <span className="font-semibold text-slate-700">{seg.name}</span>
                      </div>
                      <span className="font-mono font-bold text-slate-900">{seg.value}</span>
                    </div>
                  ))}
                </div>
              </div>
            </AnimatedCard>
          </div>
        </div>
      )}

      {/* VIEW 2: SALES FORECASTING */}
      {activeSubTab === 'forecast' && (
        <div className="space-y-6">
          <AnimatedCard hoverEffect={false} className="p-6 bg-white space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <TrendingUp className="w-5 h-5 text-[#2855B8]" />
                  <span>Time-Series Revenue Forecast & Seasonality Projection</span>
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Extrapolated moving average with 95% confidence intervals based on executive daily sales
                </p>
              </div>

              {/* Horizon Selector */}
              <div className="flex items-center gap-1.5 p-1 bg-[#F8FAFC] border border-slate-200 rounded-lg text-xs font-semibold">
                <span className="px-2 text-slate-400 font-normal">Horizon:</span>
                {[7, 14, 30, 60, 90].map((h) => (
                  <button
                    key={h}
                    onClick={() => setForecastHorizon(h)}
                    className={`px-2.5 py-1 rounded-md transition-all ${
                      forecastHorizon === h
                        ? 'bg-[#2855B8] text-white shadow-xs'
                        : 'text-slate-600 hover:text-slate-900 hover:bg-slate-200/60'
                    }`}
                  >
                    {h} Days
                  </button>
                ))}
              </div>
            </div>

            {/* Forecast KPI Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[11px] font-semibold text-slate-500">Projected Horizon</span>
                <div className="text-lg font-bold font-mono text-slate-900 mt-0.5">
                  <AnimatedCounter value={forecastHorizon} suffix=" Calendar Days" decimals={0} />
                </div>
              </div>

              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[11px] font-semibold text-slate-500">Historical Daily Avg</span>
                <div className="text-lg font-bold font-mono text-slate-900 mt-0.5">
                  <AnimatedCounter
                    value={convertAmount(forecast?.historical_baseline_daily_avg || 0)}
                    prefix={currencySymbol}
                    decimals={countryConfig.zeroDecimal ? 0 : 2}
                    locale={locale}
                  />
                </div>
              </div>

              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[11px] font-semibold text-slate-500">Trend Direction</span>
                <div className="text-lg font-bold font-mono text-[#2855B8] mt-0.5 flex items-center gap-1">
                  <span>{forecast?.trend_direction || 'STABLE'}</span>
                  {forecast?.trend_direction === 'GROWTH' && <ArrowUpRight className="w-4 h-4 text-emerald-600" />}
                  {forecast?.trend_direction === 'DECLINE' && <ArrowDownRight className="w-4 h-4 text-amber-600" />}
                </div>
              </div>

              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[11px] font-semibold text-slate-500">Confidence Band</span>
                <div className="text-lg font-bold font-mono text-emerald-600 mt-0.5">95% Two-Sided CI</div>
              </div>
            </div>

            {/* Large Interactive Forecast Chart */}
            <div className="h-[380px] w-full pt-2">
              <AnimatedChartContainer chartKey={forecastHorizon}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={forecast?.forecast_points || []} margin={{ top: 10, right: 20, left: 10, bottom: 0 }}>
                    <defs>
                      <linearGradient id="forecastArea" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2855B8" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="#2855B8" stopOpacity={0.0} />
                      </linearGradient>
                      <linearGradient id="ciBand" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#94A3B8" stopOpacity={0.2} />
                        <stop offset="95%" stopColor="#94A3B8" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#F1F5F9" />
                    <XAxis dataKey="forecast_date" tick={{ fontSize: 11, fill: '#64748B' }} tickLine={false} />
                    <YAxis
                      tick={{ fontSize: 11, fill: '#64748B' }}
                      tickLine={false}
                      axisLine={false}
                      tickFormatter={(v) => formatCompactCurrency(Number(v))}
                    />
                    <Tooltip
                      contentStyle={{ borderRadius: '0.75rem', border: '1px solid #E2E8F0', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
                      formatter={(val: any, name: any) => [
                        formatCurrency(Number(val)),
                        name === 'predicted_revenue' ? 'Projected Revenue' : name === 'upper_bound' ? 'Upper 95% Bound' : 'Lower 95% Bound',
                      ]}
                    />
                    <Legend />
                    <Area
                      name="Upper 95% CI"
                      type="monotone"
                      dataKey="upper_bound"
                      stroke="#94A3B8"
                      strokeDasharray="3 3"
                      fill="url(#ciBand)"
                      isAnimationActive={!shouldReduceMotion}
                      animationBegin={0}
                      animationDuration={950}
                      animationEasing="ease-out"
                    />
                    <Area
                      name="Lower 95% CI"
                      type="monotone"
                      dataKey="lower_bound"
                      stroke="#CBD5E1"
                      strokeDasharray="3 3"
                      fill="none"
                      isAnimationActive={!shouldReduceMotion}
                      animationBegin={180}
                      animationDuration={950}
                      animationEasing="ease-out"
                    />
                    <Area
                      name="Projected Revenue"
                      type="monotone"
                      dataKey="predicted_revenue"
                      stroke="#2855B8"
                      strokeWidth={3}
                      fill="url(#forecastArea)"
                      activeDot={{ r: 6, fill: '#2855B8', stroke: '#FFFFFF', strokeWidth: 2 }}
                      isAnimationActive={!shouldReduceMotion}
                      animationBegin={340}
                      animationDuration={1150}
                      animationEasing="ease-out"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </AnimatedChartContainer>
            </div>
          </AnimatedCard>
        </div>
      )}

      {/* VIEW 3: CUSTOMER RFM SEGMENTATION */}
      {activeSubTab === 'segmentation' && (
        <div className="space-y-6">
          {/* Segment Summary Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {Object.entries(segmentation?.summary.segment_counts || {}).map(([name, count]) => (
              <div key={name} className="bi-card p-3.5 bg-white border border-slate-200">
                <div className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: SEGMENT_COLORS[name] || '#94A3B8' }} />
                  <span className="text-xs font-semibold text-slate-600 truncate">{name}</span>
                </div>
                <div className="text-lg font-bold font-mono text-slate-900 mt-1">{count}</div>
              </div>
            ))}
          </div>

          {/* Interactive Segmentation Table */}
          <div className="bi-card p-0 overflow-hidden bg-white border border-slate-200">
            <div className="p-4 border-b border-[#E5E9F2] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Users className="w-4 h-4 text-[#2855B8]" />
                <span className="text-xs font-bold text-slate-900">Customer Segment Profiles & Recommended Actions</span>
              </div>

              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Filter by Customer ID or Segment..."
                  value={customerSearch}
                  onChange={(e) => setCustomerSearch(e.target.value)}
                  className="pl-8 pr-3 py-1.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-xs focus:outline-none focus:border-[#2855B8] w-64"
                />
              </div>
            </div>

            <div className="overflow-x-auto max-h-[500px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0 z-10">
                  <tr>
                    <th className="py-3 px-4">Customer ID</th>
                    <th className="py-3 px-4 text-center">Segment</th>
                    <th className="py-3 px-4 text-right">Orders</th>
                    <th className="py-3 px-4 text-right">Net Value</th>
                    <th className="py-3 px-4 text-right">Recency (Days)</th>
                    <th className="py-3 px-4 text-right">Return Rate</th>
                    <th className="py-3 px-4">Recommended Engagement Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {filteredSegments.map((cust) => (
                    <tr key={cust.customer_id} className="hover:bg-slate-50 transition-colors">
                      <td className="py-3 px-4 font-mono font-bold text-[#2855B8]">#{cust.customer_id}</td>
                      <td className="py-3 px-4 text-center">
                        <span
                          className="px-2.5 py-0.5 rounded-full text-[10px] font-semibold font-mono border"
                          style={{
                            backgroundColor: `${SEGMENT_COLORS[cust.segment_label]}15`,
                            color: SEGMENT_COLORS[cust.segment_label],
                            borderColor: `${SEGMENT_COLORS[cust.segment_label]}40`,
                          }}
                        >
                          {cust.segment_label}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-slate-700">{cust.total_orders}</td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-slate-900">
                        {formatCurrency(cust.net_monetary_value)}
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-slate-600">{cust.recency_days}d</td>
                      <td className="py-3 px-4 text-right font-mono text-amber-700">{cust.return_rate_pct}%</td>
                      <td className="py-3 px-4 text-slate-600 font-medium">{cust.recommended_action}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* VIEW 4: PURCHASE PROPENSITY & CHURN PREDICTION */}
      {activeSubTab === 'propensity' && (
        <div className="space-y-6">
          <div className="bi-card p-6 bg-white space-y-6">
            <div className="border-b border-slate-100 pb-4">
              <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <Target className="w-5 h-5 text-[#8B5CF6]" />
                <span>Customer Repeat Purchase Propensity & Churn Risk</span>
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Simulates 30-day repeat purchase probability, churn risk classification, and key driver attribution
              </p>
            </div>

            {/* Customer Picker & Action */}
            <div className="flex flex-col sm:flex-row sm:items-center gap-4 bg-[#F8FAFC] p-4 rounded-xl border border-slate-200">
              <div className="flex-1 space-y-1">
                <label className="text-xs font-semibold text-slate-700">Enter Customer ID:</label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    value={targetCustomerId}
                    onChange={(e) => setTargetCustomerId(Number(e.target.value))}
                    className="px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-mono font-bold text-slate-800 w-44 focus:outline-none focus:border-[#8B5CF6]"
                  />
                  <button
                    onClick={() => handlePredictCustomer(targetCustomerId)}
                    disabled={predictionLoading}
                    className="px-4 py-1.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-xs font-semibold shadow-sm transition-all disabled:opacity-50"
                  >
                    {predictionLoading ? 'Calculating...' : 'Run Prediction'}
                  </button>
                </div>
              </div>

              {/* Quick Select Buttons */}
              <div className="space-y-1">
                <span className="text-[11px] font-semibold text-slate-500">Quick Test Customers:</span>
                <div className="flex flex-wrap gap-1.5">
                  {PRESET_CUSTOMERS.map((cid) => (
                    <button
                      key={cid}
                      onClick={() => handlePredictCustomer(cid)}
                      className={`px-2.5 py-1 rounded-md text-xs font-mono font-semibold transition-all border ${
                        targetCustomerId === cid
                          ? 'bg-[#8B5CF6] text-white border-[#8B5CF6]'
                          : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-100'
                      }`}
                    >
                      #{cid}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {predictionError && (
              <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0" />
                <span>{predictionError}</span>
              </div>
            )}

            {/* Prediction Output Card */}
            {prediction && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-6 pt-2">
                {/* Score Meters */}
                <div className="p-5 rounded-xl bg-white border border-slate-200 space-y-4">
                  <div>
                    <div className="flex justify-between text-xs font-bold text-slate-800 mb-1">
                      <span>30-Day Repeat Purchase Propensity</span>
                      <span className="font-mono text-emerald-600">
                        <AnimatedCounter value={prediction.purchase_propensity_score * 100} suffix="%" decimals={1} />
                      </span>
                    </div>
                    <AnimatedProgressBar
                      percentage={prediction.purchase_propensity_score * 100}
                      color="#10B981"
                      className="h-3 rounded-full"
                      delay={0.08}
                    />
                  </div>

                  <div>
                    <div className="flex justify-between text-xs font-bold text-slate-800 mb-1">
                      <span>Customer Churn Risk</span>
                      <span className="font-mono text-red-500">
                        <AnimatedCounter value={prediction.churn_risk_score * 100} suffix="%" decimals={1} />
                      </span>
                    </div>
                    <AnimatedProgressBar
                      percentage={prediction.churn_risk_score * 100}
                      color="#EF4444"
                      className="h-3 rounded-full"
                      delay={0.18}
                    />
                  </div>
                </div>

                {/* Risk Classification & Projected Value */}
                <div className="p-5 rounded-xl bg-white border border-slate-200 flex flex-col justify-between">
                  <div>
                    <span className="text-xs font-semibold text-slate-500">Churn Risk Classification</span>
                    <div className="mt-1">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-bold font-mono border ${
                          prediction.risk_tier === 'LOW'
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : prediction.risk_tier === 'MEDIUM'
                            ? 'bg-amber-50 text-amber-700 border-amber-200'
                            : 'bg-red-50 text-red-700 border-red-200'
                        }`}
                      >
                        {prediction.risk_tier} RISK TIER
                      </span>
                    </div>
                  </div>

                  <div className="mt-4 pt-4 border-t border-slate-100">
                    <span className="text-xs font-semibold text-slate-500">Expected 30-Day Order Value</span>
                    <div className="text-2xl font-bold font-mono text-slate-900 mt-0.5">
                      <AnimatedCounter
                        value={convertAmount(prediction.predicted_order_value_next_30d)}
                        prefix={currencySymbol}
                        decimals={countryConfig.zeroDecimal ? 0 : 2}
                        locale={locale}
                      />
                    </div>
                  </div>
                </div>

                {/* Key Drivers */}
                <div className="p-5 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                  <span className="text-xs font-bold text-slate-900">Key Attribution Drivers:</span>
                  <div className="space-y-1.5 pt-1">
                    {prediction.key_drivers.map((driver, idx) => (
                      <div key={idx} className="flex items-start gap-2 text-xs text-slate-700">
                        <span className="text-purple-600 font-bold">•</span>
                        <span>{driver}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* VIEW 5: PRODUCT RECOMMENDATIONS */}
      {activeSubTab === 'recommendations' && (
        <div className="space-y-6">
          <div className="bi-card p-6 bg-white space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <Sparkles className="w-5 h-5 text-[#F59E0B]" />
                  <span>Product Cross-Sell & Market Basket Recommendations</span>
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Recommends items based on co-purchase market basket affinity with top seller velocity fallback
                </p>
              </div>

              {/* Quick Select Product SKUs */}
              <div className="flex items-center gap-1.5">
                <span className="text-xs text-slate-400 font-medium">Quick SKU:</span>
                {PRESET_PRODUCTS.map((sku) => (
                  <button
                    key={sku}
                    onClick={() => handleQueryRecommendations(sku)}
                    className={`px-2.5 py-1 rounded-md text-xs font-mono font-semibold transition-all border ${
                      targetStockCode === sku
                        ? 'bg-[#F59E0B] text-white border-[#F59E0B]'
                        : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    {sku}
                  </button>
                ))}
              </div>
            </div>

            {/* Recommendations Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {recommendations?.recommendations.map((rec, i) => (
                <div key={`${rec.stock_code}-${i}`} className="p-4 rounded-xl bg-white border border-slate-200 hover:border-amber-300 transition-all hover:shadow-sm space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <span className="px-2 py-0.5 rounded-md bg-blue-50 text-[#2855B8] font-mono font-bold text-xs">
                      SKU: {rec.stock_code}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold font-mono border ${
                        rec.recommendation_basis === 'CO_PURCHASE_AFFINITY' || rec.recommendation_basis === 'ITEM_BASKET_CF'
                          ? 'bg-purple-50 text-purple-700 border-purple-200'
                          : rec.recommendation_basis === 'CONTENT_SIMILARITY_HYBRID'
                          ? 'bg-blue-50 text-[#2855B8] border-blue-200'
                          : 'bg-amber-50 text-amber-700 border-amber-200'
                      }`}
                    >
                      {rec.recommendation_basis === 'CO_PURCHASE_AFFINITY'
                        ? 'AFFINITY PAIR'
                        : rec.recommendation_basis === 'ITEM_BASKET_CF'
                        ? 'BASKET CF'
                        : rec.recommendation_basis === 'CONTENT_SIMILARITY_HYBRID'
                        ? 'CONTENT HYBRID'
                        : 'TOP VELOCITY'}
                    </span>
                  </div>

                  <div className="flex items-start gap-3">
                    <ProductThumbnail stockCode={rec.stock_code} description={rec.description} size="md" />
                    <div className="text-sm font-semibold text-slate-800 line-clamp-2 min-h-[40px]">
                      {rec.description || 'Commercial catalog item'}
                    </div>
                  </div>

                  <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-xs">
                    <span className="text-slate-500">Affinity Score:</span>
                    <span className="font-mono font-bold text-emerald-600">
                      {(rec.affinity_score * 100).toFixed(1)}% Match
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* VIEW 6: MODEL REGISTRY, TRAINING & PREDICTION HISTORY (Milestone 11) */}
      {activeSubTab === 'registry' && (
        <div className="space-y-6">
          {/* Train New Reproducible Model */}
          <div className="bi-card p-5 bg-white flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Cpu className="w-4 h-4 text-[#2855B8]" />
                <span>Reproducible ML Model Training & Artifact Storage</span>
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Trains leakage-checked models on the active dataset, saves SHA-256 verified artifacts to local storage, and registers metrics in MySQL.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={trainModelName}
                onChange={(e) => setTrainModelName(e.target.value as any)}
                className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs bg-white font-semibold"
              >
                <option value="CUSTOMER_SEGMENTATION">Customer Segmentation (K-Means)</option>
                <option value="SALES_FORECAST">Sales Forecast (Ridge Lag)</option>
                <option value="PURCHASE_PROPENSITY">Purchase Propensity (Logistic)</option>
                <option value="PRODUCT_RECOMMENDATION">Product Recommender (Velocity)</option>
              </select>
              {canTrainModels && (
                <button
                  onClick={handleTrainModel}
                  disabled={trainingBusy}
                  className="flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold disabled:opacity-50"
                >
                  {trainingBusy ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                  <span>{trainingBusy ? 'Training...' : 'Train Candidate'}</span>
                </button>
              )}
            </div>
          </div>

          {registryMsg && (
            <div className="p-3 rounded-xl bg-blue-50 border border-blue-200 text-xs text-blue-900">{registryMsg}</div>
          )}

          {/* Model Registry Table */}
          <div className="bi-card p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-bold text-slate-900">ML Model Registry ({modelsList.length} versions)</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold">
                  <tr>
                    <th className="py-2.5 px-4">Version ID</th>
                    <th className="py-2.5 px-4">Model Family</th>
                    <th className="py-2.5 px-4">Tag / Type</th>
                    <th className="py-2.5 px-4">Algorithm & Metrics</th>
                    <th className="py-2.5 px-4 text-center">Status</th>
                    <th className="py-2.5 px-4 text-center">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {modelsList.map((m) => (
                    <tr key={m.model_version_id} className="hover:bg-slate-50">
                      <td className="py-2.5 px-4 font-mono font-bold text-[#2855B8]">{m.model_version_id}</td>
                      <td className="py-2.5 px-4 font-mono text-[11px]">{m.model_name}</td>
                      <td className="py-2.5 px-4">
                        <span className="font-mono text-[11px]">{m.version_tag}</span>
                        <span
                          className={`ml-2 px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                            m.is_heuristic ? 'bg-amber-50 text-amber-700 border border-amber-200' : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          }`}
                        >
                          {m.is_heuristic ? 'Heuristic' : 'Trained'}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 text-[11px] text-slate-600">
                        <div className="font-semibold text-slate-800">{m.algorithm}</div>
                        <div className="font-mono text-[10px] text-slate-500 truncate max-w-md">
                          {Object.entries(m.evaluation_metrics_json || {})
                            .filter(([k]) => !['benchmark_comparison', 'segment_profiles', 'charts', 'slice_errors', 'calendar_continuity', 'sample_recommendations'].includes(k))
                            .map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`)
                            .join(' | ') || 'Baseline heuristic'}
                        </div>
                      </td>
                      <td className="py-2.5 px-4 text-center">
                        {m.is_active ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-semibold">
                            <CheckCircle2 className="w-3 h-3" /> ACTIVE
                          </span>
                        ) : (
                          <span className="text-[11px] font-mono text-slate-400">{m.training_status}</span>
                        )}
                      </td>
                      <td className="py-2.5 px-4 text-center">
                        {!m.is_active && canTrainModels ? (
                          <button
                            onClick={() => handleActivateModel(m.model_version_id)}
                            className="px-2.5 py-1 rounded-md bg-slate-100 hover:bg-blue-50 text-slate-700 hover:text-[#2855B8] text-[11px] font-semibold"
                          >
                            Activate
                          </button>
                        ) : (
                          <span className="text-slate-400 text-[11px]">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Prediction History Table */}
          <div className="bi-card p-0 overflow-hidden bg-white">
            <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
              <span className="text-xs font-bold text-slate-900 flex items-center gap-2">
                <History className="w-4 h-4 text-[#25B8BA]" />
                <span>ML Prediction History ({predHistory.length} recorded inferences)</span>
              </span>
            </div>
            <div className="overflow-x-auto max-h-[380px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold sticky top-0">
                  <tr>
                    <th className="py-2.5 px-4">Prediction ID</th>
                    <th className="py-2.5 px-4">Type</th>
                    <th className="py-2.5 px-4">Model Version</th>
                    <th className="py-2.5 px-4">Summary</th>
                    <th className="py-2.5 px-4 text-right">Latency</th>
                    <th className="py-2.5 px-4">Created At</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {predHistory.map((p) => (
                    <tr key={p.prediction_id} className="hover:bg-slate-50">
                      <td className="py-2 px-4 font-mono font-bold text-[#2855B8]">{p.prediction_id}</td>
                      <td className="py-2 px-4 font-mono text-[11px]">{p.prediction_type}</td>
                      <td className="py-2 px-4 font-mono text-[11px]">
                        {p.model_version_id}
                        {p.is_heuristic !== null && (
                          <span className="ml-1.5 text-[10px] text-slate-500">({p.is_heuristic ? 'Heuristic' : 'Trained'})</span>
                        )}
                      </td>
                      <td className="py-2 px-4 font-mono text-[10px] text-slate-600 max-w-xs truncate">
                        {JSON.stringify(p.output_summary_json)}
                      </td>
                      <td className="py-2 px-4 text-right font-mono text-slate-600">
                        {p.latency_ms !== null ? `${p.latency_ms.toFixed(1)} ms` : '—'}
                      </td>
                      <td className="py-2 px-4 text-slate-500 text-[11px]">{p.created_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
      </motion.div>
      </AnimatePresence>
    </AnimatedPage>
  );
};
