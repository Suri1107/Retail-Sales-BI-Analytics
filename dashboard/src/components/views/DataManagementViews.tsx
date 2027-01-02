import React, { useEffect, useState, useRef } from 'react';
import {
  Database,
  UploadCloud,
  CheckCircle2,
  FileSpreadsheet,
  Play,
  Shield,
  Clock,
  RefreshCw,
  XCircle,
  FileCheck,
  Lock,
  Layers,
  Check,
  Download,
  HardDrive,
  Loader2,
} from 'lucide-react';
import {
  ActiveVersionResponse,
  ManifestItem,
  DatasetUploadResponse,
  DatasetProcessResponse,
  DatasetActivateResponse,
  DatasetHistoryItem,
} from '../../types';
import { apiService } from '../../services/api';
import { HandwrittenUploadPanel } from '../datasets/HandwrittenUploadPanel';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { AnimatedPage } from '../common/MotionPrimitives';
import { ErrorState } from '../common/ErrorState';
import { AuthRequiredState } from '../common/AuthRequiredState';
import { useAuth } from '../../context/AuthContext';

interface DataManagementViewsProps {
  viewType: 'data-uploads' | 'data-versions';
  refreshTrigger: number;
}

export const DataManagementViews: React.FC<DataManagementViewsProps> = ({ viewType, refreshTrigger }) => {
  const { isAuthenticated, isLoading: authLoading, user } = useAuth();
  
  // Data states
  const [activeVersion, setActiveVersion] = useState<ActiveVersionResponse | null>(null);
  const [manifests, setManifests] = useState<ManifestItem[]>([]);
  const [uploadHistory, setUploadHistory] = useState<DatasetHistoryItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Upload & Pipeline Lifecycle states
  const [dragActive, setDragActive] = useState<boolean>(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [isUploading, setIsUploading] = useState<boolean>(false);
  const [uploadResult, setUploadResult] = useState<DatasetUploadResponse | null>(null);

  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [processResult, setProcessResult] = useState<DatasetProcessResponse | null>(null);

  const [isActivating, setIsActivating] = useState<boolean>(false);
  const [activateResult, setActivateResult] = useState<DatasetActivateResponse | null>(null);

  const [processingUploadId, setProcessingUploadId] = useState<string | null>(null);
  const [activatingUploadId, setActivatingUploadId] = useState<string | null>(null);
  const [ingestMode, setIngestMode] = useState<'spreadsheet' | 'handwritten'>('spreadsheet');

  const [pipelineError, setPipelineError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // Role permissions: ADMIN, TENANT_ADMIN, or OPERATOR owning a private WS_* workspace can activate datasets
  const isAdmin =
    user?.role === 'ADMIN' ||
    user?.role === 'TENANT_ADMIN' ||
    (user?.role === 'OPERATOR' && (user?.tenant_id || '').startsWith('WS_'));

  // Load Active Version Pointer and Manifests
  const fetchDataManagementData = async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const [actResp, manResp, histResp] = await Promise.all([
        apiService.getActiveDataset().catch(() => null),
        apiService.getManifests().catch(() => ({ items: [], total_count: 0 })),
        apiService.getDatasetHistory().catch(() => ({ items: [], total_count: 0 })),
      ]);
      if (actResp) setActiveVersion(actResp);
      if (manResp) setManifests(manResp.items);
      if (histResp) setUploadHistory(histResp.items);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load dataset metadata.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchDataManagementData();
    } else {
      setLoading(false);
    }
  }, [isAuthenticated, refreshTrigger]);

  // File Drag & Drop handlers
  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileSelected(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      handleFileSelected(e.target.files[0]);
    }
  };

  const handleFileSelected = (file: File) => {
    const validExts = ['.csv', '.xlsx', '.xls'];
    const lowerName = file.name.toLowerCase();
    const isValid = validExts.some((ext) => lowerName.endsWith(ext));

    if (!isValid) {
      setPipelineError('Invalid file type. Please upload a valid CSV (.csv) or Excel spreadsheet (.xlsx, .xls).');
      return;
    }

    if (file.size > 50 * 1024 * 1024) {
      setPipelineError('File size exceeds the 50MB platform limit.');
      return;
    }

    setPipelineError(null);
    setSuccessMessage(null);
    setSelectedFile(file);
    setUploadResult(null);
    setProcessResult(null);
    setActivateResult(null);
    setUploadProgress(0);
  };

  // Step 1: Upload and Register File
  const uploadFileToWorkspace = async (fileToUpload: File) => {
    setIsUploading(true);
    setPipelineError(null);
    setSuccessMessage(null);
    setUploadProgress(0);

    try {
      const resp = await apiService.uploadDataset(fileToUpload, 'ONLINE_RETAIL', (pct) => {
        setUploadProgress(pct);
      });
      setUploadResult(resp);
      setSuccessMessage(`File "${resp.file_name}" uploaded successfully! Initialized upload ID: ${resp.upload_id}`);
      await fetchDataManagementData();
    } catch (err: any) {
      setPipelineError(err.response?.data?.detail || err.message || 'Dataset upload failed.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    await uploadFileToWorkspace(selectedFile);
  };

  // Step 2: Process Medallion Pipeline (Staging -> Work -> Manifest Preparation)
  const handleProcess = async () => {
    if (!uploadResult) return;
    setIsProcessing(true);
    setPipelineError(null);
    setSuccessMessage(null);

    try {
      const resp = await apiService.processDataset(
        uploadResult.upload_id,
        uploadResult.fencing_token,
        uploadResult.dataset_id
      );
      setProcessResult(resp);
      setSuccessMessage(
        `Pipeline processed successfully! Staged: ${resp.staged_record_count.toLocaleString()}, Valid Work: ${resp.valid_work_record_count.toLocaleString()}, Quarantined: ${resp.quarantine_record_count.toLocaleString()}`
      );
      // Refresh manifest history in background
      apiService.getManifests().then((res) => setManifests(res.items)).catch(() => {});
    } catch (err: any) {
      setPipelineError(err.response?.data?.detail || err.message || 'Pipeline processing failed.');
    } finally {
      setIsProcessing(false);
    }
  };

  // Step 3: Commit to Silver and Atomically Swap Active Pointer (Admin only)
  const handleActivate = async () => {
    if (!uploadResult) return;
    setIsActivating(true);
    setPipelineError(null);
    setSuccessMessage(null);

    try {
      const resp = await apiService.activateDataset(
        uploadResult.upload_id,
        uploadResult.fencing_token,
        uploadResult.dataset_id
      );
      setActivateResult(resp);
      setSuccessMessage(
        `Dataset version activated successfully! Gold analytical views are now routing to upload ${resp.active_upload_id} (Token: ${resp.active_fencing_token}).`
      );
      // Refresh active dataset and manifests immediately
      await fetchDataManagementData();
    } catch (err: any) {
      setPipelineError(err.response?.data?.detail || err.message || 'Activation failed.');
    } finally {
      setIsActivating(false);
    }
  };

  const handleRowProcess = async (m: ManifestItem) => {
    setProcessingUploadId(m.upload_id);
    setPipelineError(null);
    setSuccessMessage(null);
    try {
      const resp = await apiService.processDataset(m.upload_id, m.fencing_token, m.dataset_id);
      setSuccessMessage(
        `Processed ${m.upload_id}: Staged ${resp.staged_record_count.toLocaleString()}, Valid ${resp.valid_work_record_count.toLocaleString()}, Quarantined ${resp.quarantine_record_count.toLocaleString()}.`
      );
      await fetchDataManagementData();
    } catch (err: any) {
      setPipelineError(err.response?.data?.detail || err.message || 'Pipeline processing failed.');
    } finally {
      setProcessingUploadId(null);
    }
  };

  const handleRowActivate = async (m: ManifestItem) => {
    setActivatingUploadId(m.upload_id);
    setPipelineError(null);
    setSuccessMessage(null);
    try {
      const resp = await apiService.activateDataset(m.upload_id, m.fencing_token, m.dataset_id);
      setSuccessMessage(
        `Dataset ${resp.active_upload_id} (Token #${resp.active_fencing_token}) is now the Active Pointer!`
      );
      await fetchDataManagementData();
    } catch (err: any) {
      setPipelineError(err.response?.data?.detail || err.message || 'Activation failed.');
    } finally {
      setActivatingUploadId(null);
    }
  };

  if (authLoading || (isAuthenticated && loading)) return <LoadingSkeleton rows={6} className="p-6" />;

  if (!isAuthenticated) {
    return (
      <AuthRequiredState
        title="Data Management Authentication Required"
        description="Please log in to inspect dataset versions, staging manifests, and file upload registries."
      />
    );
  }

  if (error) return <div className="p-6"><ErrorState title="Data Management Error" message={error} onRetry={fetchDataManagementData} /></div>;

  return (
    <AnimatedPage className="p-6 space-y-6 max-w-[1600px] mx-auto text-slate-800">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            {viewType === 'data-uploads' ? <UploadCloud className="w-5 h-5 text-[#2855B8]" /> : <Database className="w-5 h-5 text-[#25B8BA]" />}
            {viewType === 'data-uploads' ? 'Dataset Ingestion & Medallion Pipeline' : 'Active Dataset Versions & Routing'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'data-uploads'
              ? 'Multi-tenant file ingestion, 3-level concurrency control, staging validation, and atomic Silver activation'
              : 'Active dataset routing pointer registry (L3 Lock Target) routing queries to Silver & Gold views'}
          </p>
        </div>

        <button
          onClick={fetchDataManagementData}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm transition-all"
        >
          <RefreshCw className="w-3.5 h-3.5 text-slate-500" />
          <span>Refresh Status</span>
        </button>
      </div>

      {/* Global Alerts / Banners */}
      {pipelineError && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5">
          <XCircle className="w-4 h-4 text-red-600 mt-0.5 flex-shrink-0" />
          <div className="space-y-1">
            <span className="font-bold">Operation Failed</span>
            <p className="text-red-700 font-mono text-[11px]">{pipelineError}</p>
          </div>
        </div>
      )}

      {successMessage && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-start gap-2.5">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 flex-shrink-0" />
          <div className="space-y-0.5">
            <span className="font-bold">Operation Successful</span>
            <p className="text-emerald-700 text-[11px]">{successMessage}</p>
          </div>
        </div>
      )}

      {/* TOP SECTION: Active Version Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bi-card p-4">
          <span className="text-xs font-semibold text-slate-500">Active Routing Upload ID</span>
          <div className="text-base font-mono font-bold text-slate-900 mt-1 truncate" title={activeVersion?.active_upload_id || 'N/A'}>
            {activeVersion?.active_upload_id || 'No active upload'}
          </div>
          <div className="text-[11px] text-[#10B981] font-semibold mt-1 flex items-center gap-1">
            <CheckCircle2 className="w-3.5 h-3.5" /> LIVE ROUTING ACTIVE
          </div>
        </div>

        <div className="bi-card p-4">
          <span className="text-xs font-semibold text-slate-500">Concurrency Fencing Token</span>
          <div className="text-base font-mono font-bold text-slate-900 mt-1">
            Token #{activeVersion?.active_fencing_token ?? 0}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Monotonic L3 Protection</div>
        </div>

        <div className="bi-card p-4">
          <span className="text-xs font-semibold text-slate-500">Activated By</span>
          <div className="text-base font-mono font-bold text-slate-900 mt-1 truncate">
            {activeVersion?.activated_by_user || 'system_bootstrap'}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            {activeVersion?.activated_at ? new Date(activeVersion.activated_at).toLocaleString() : 'N/A'}
          </div>
        </div>

        <div className="bi-card p-4">
          <span className="text-xs font-semibold text-slate-500">Domain & Tenant</span>
          <div className="text-base font-mono font-bold text-slate-900 mt-1 truncate">
            {activeVersion?.dataset_id || 'ONLINE_RETAIL'}
          </div>
          <div className="text-[11px] text-[#2855B8] font-semibold mt-1">
            Tenant: {activeVersion?.tenant_id || user?.tenant_id || 'TENANT_DEFAULT'}
          </div>
        </div>
      </div>

      {/* VIEW 1: DATASET INGESTION & PIPELINE (data-uploads) */}
      {viewType === 'data-uploads' && (
        <div className="space-y-6">
          {/* Ingestion Mode Switcher */}
          <div className="inline-flex flex-wrap items-center gap-1.5 p-1 rounded-xl bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
            <button
              type="button"
              onClick={() => setIngestMode('spreadsheet')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                ingestMode === 'spreadsheet'
                  ? 'bg-[#2855B8] text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900'
              }`}
            >
              Spreadsheet (CSV / XLSX)
            </button>
            <button
              type="button"
              onClick={() => setIngestMode('handwritten')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                ingestMode === 'handwritten'
                  ? 'bg-[#2855B8] text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900'
              }`}
            >
              Handwritten Scan (Image)
            </button>
          </div>

          {ingestMode === 'handwritten' ? (
            <HandwrittenUploadPanel
              onConfirmUpload={uploadFileToWorkspace}
              isUploading={isUploading}
            />
          ) : (
            <div className="bi-card p-6 bg-white space-y-4">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <UploadCloud className="w-4 h-4 text-[#2855B8]" />
                <span>1. Upload Raw Dataset File</span>
              </h3>

            <div
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className={`border-2 border-dashed rounded-xl p-8 flex flex-col items-center justify-center text-center cursor-pointer transition-all ${
                dragActive
                  ? 'border-[#2855B8] bg-blue-50/50'
                  : selectedFile
                  ? 'border-emerald-400 bg-emerald-50/20'
                  : 'border-slate-300 hover:border-[#2855B8] bg-[#F8FAFC]'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.xlsx,.xls"
                onChange={handleFileChange}
                className="hidden"
              />

              <div className="w-12 h-12 rounded-xl bg-blue-50 flex items-center justify-center text-[#2855B8] mb-3">
                <FileSpreadsheet className="w-6 h-6" />
              </div>

              {selectedFile ? (
                <div className="space-y-1">
                  <div className="text-sm font-bold text-slate-900">{selectedFile.name}</div>
                  <div className="text-xs font-mono text-slate-500">
                    {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB • Ready for staging upload
                  </div>
                  <div className="text-[11px] text-[#2855B8] font-semibold pt-1">Click or drag another file to replace</div>
                </div>
              ) : (
                <div className="space-y-1">
                  <div className="text-sm font-bold text-slate-800">Drag and drop CSV or Excel dataset here</div>
                  <div className="text-xs text-slate-500">Supports .csv, .xlsx, .xls (up to 50MB)</div>
                  <div className="pt-2">
                    <span className="px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50">
                      Browse Files
                    </span>
                  </div>
                </div>
              )}
            </div>

            {/* Upload Action and Progress */}
            {selectedFile && !uploadResult && (
              <div className="space-y-3 pt-2">
                {isUploading && (
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-xs font-semibold text-slate-600">
                      <span>Uploading and streaming into raw_dataset_uploads...</span>
                      <span>{uploadProgress}%</span>
                    </div>
                    <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                      <div
                        className="bg-[#2855B8] h-2 rounded-full transition-all duration-300"
                        style={{ width: `${uploadProgress}%` }}
                      />
                    </div>
                  </div>
                )}

                <div className="flex justify-end">
                  <button
                    onClick={handleUpload}
                    disabled={isUploading}
                    className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#2855B8] hover:bg-[#1E4296] text-white text-xs font-semibold shadow-sm transition-all disabled:opacity-50"
                  >
                    {isUploading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <UploadCloud className="w-3.5 h-3.5" />}
                    <span>{isUploading ? 'Uploading...' : 'Upload & Register Attempt'}</span>
                  </button>
                </div>
              </div>
            )}
            </div>
          )}

          {/* Step 2 & 3: Pipeline Processing & Activation Card */}
          {uploadResult && (
            <div className="bi-card p-6 bg-white space-y-6 border border-slate-200">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-4">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                    <Layers className="w-4 h-4 text-[#25B8BA]" />
                    <span>2. Medallion Pipeline Orchestration</span>
                  </h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Upload ID: <span className="font-mono font-bold text-slate-800">{uploadResult.upload_id}</span> • Fencing Token:{' '}
                    <span className="font-mono font-bold text-slate-800">#{uploadResult.fencing_token}</span>
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-1 rounded-full bg-blue-50 text-[#2855B8] text-xs font-mono font-semibold border border-blue-200">
                    Status: {processResult ? processResult.status : uploadResult.status}
                  </span>
                </div>
              </div>

              {/* Upload Registration Summary */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-[#F8FAFC] p-4 rounded-xl border border-slate-200 text-xs">
                <div>
                  <span className="text-slate-500 font-semibold">Source File</span>
                  <div className="font-medium text-slate-800 truncate mt-0.5">{uploadResult.file_name}</div>
                </div>
                <div>
                  <span className="text-slate-500 font-semibold">Raw Lines Staged</span>
                  <div className="font-bold font-mono text-slate-900 mt-0.5">
                    {uploadResult.rows_staged_raw.toLocaleString()} rows
                  </div>
                </div>
                <div>
                  <span className="text-slate-500 font-semibold">File Size</span>
                  <div className="font-mono text-slate-700 mt-0.5">
                    {(uploadResult.file_size_bytes / (1024 * 1024)).toFixed(2)} MB
                  </div>
                </div>
              </div>

              {/* Processing Pipeline Action */}
              {!processResult && (
                <div className="p-4 rounded-xl bg-blue-50/50 border border-blue-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <div className="text-xs font-bold text-slate-900">Ready to execute 3-stage validation pipeline:</div>
                    <div className="text-[11px] text-slate-600 font-mono mt-0.5">
                      sp_stage_raw_transactions → sp_transform_to_work → sp_validate_and_prepare_manifest
                    </div>
                  </div>

                  <button
                    onClick={handleProcess}
                    disabled={isProcessing}
                    className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#25B8BA] hover:bg-[#1DA0A2] text-white text-xs font-semibold shadow-sm transition-all disabled:opacity-50 flex-shrink-0"
                  >
                    {isProcessing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                    <span>{isProcessing ? 'Processing Pipeline...' : 'Process Dataset Pipeline'}</span>
                  </button>
                </div>
              )}

              {/* Validation & Manifest Results */}
              {processResult && (
                <div className="space-y-4">
                  <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                    <FileCheck className="w-4 h-4 text-emerald-600" />
                    <span>Pipeline Validation & Reconciliation Audit</span>
                  </h4>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="p-3.5 rounded-xl bg-white border border-slate-200">
                      <span className="text-[11px] font-semibold text-slate-500">Staged Raw Records</span>
                      <div className="text-lg font-bold font-mono text-slate-900 mt-0.5">
                        {processResult.staged_record_count.toLocaleString()}
                      </div>
                      <div className="text-[10px] text-slate-400 mt-0.5">SHA-256 Fingerprinted</div>
                    </div>

                    <div className="p-3.5 rounded-xl bg-white border border-slate-200">
                      <span className="text-[11px] font-semibold text-slate-500">Valid Work Records</span>
                      <div className="text-lg font-bold font-mono text-emerald-600 mt-0.5">
                        {processResult.valid_work_record_count.toLocaleString()}
                      </div>
                      <div className="text-[10px] text-emerald-700 font-semibold mt-0.5 flex items-center gap-1">
                        <Check className="w-3 h-3" /> Conformed & Validated
                      </div>
                    </div>

                    <div className="p-3.5 rounded-xl bg-white border border-slate-200">
                      <span className="text-[11px] font-semibold text-slate-500">Quarantined Records</span>
                      <div className="text-lg font-bold font-mono text-amber-600 mt-0.5">
                        {processResult.quarantine_record_count.toLocaleString()}
                      </div>
                      <div className="text-[10px] text-amber-700 mt-0.5">Flagged for Audit Review</div>
                    </div>
                  </div>

                  {/* 3-Stage Reconciliation Checklist */}
                  <div className="p-3.5 rounded-xl bg-[#F8FAFC] border border-slate-200 space-y-2">
                    <div className="text-xs font-bold text-slate-800">Reconciliation Gate Checks:</div>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                      <div className="flex items-center gap-2">
                        {processResult.stage1_reconciled ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                        ) : (
                          <XCircle className="w-4 h-4 text-red-500" />
                        )}
                        <span className="text-slate-700">Stage 1: Raw ↔ Staging</span>
                      </div>
                      <div className="flex items-center gap-2">
                        {processResult.stage2_reconciled ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                        ) : (
                          <XCircle className="w-4 h-4 text-red-500" />
                        )}
                        <span className="text-slate-700">Stage 2: Staging ↔ Work</span>
                      </div>
                      <div className="flex items-center gap-2">
                        {processResult.stage3_reconciled ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                        ) : (
                          <XCircle className="w-4 h-4 text-red-500" />
                        )}
                        <span className="text-slate-700">Stage 3: Reconciliation Manifest</span>
                      </div>
                    </div>
                  </div>

                  {/* Step 3: Administrator-only Commit & Activate Action */}
                  <div className="pt-2 border-t border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div>
                      <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                        <Shield className="w-3.5 h-3.5 text-[#2855B8]" />
                        <span>3. Commit to Silver Ledger & Atomically Activate</span>
                      </div>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        Commits validated work records to Silver and atomically swaps the active pointer under L3 lock protection.
                      </p>
                    </div>

                    {isAdmin ? (
                      <button
                        onClick={handleActivate}
                        disabled={isActivating || !!activateResult}
                        className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#152747] hover:bg-[#1E3764] text-white text-xs font-semibold shadow-sm transition-all disabled:opacity-50 flex-shrink-0"
                      >
                        {isActivating ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Shield className="w-3.5 h-3.5" />}
                        <span>
                          {activateResult ? 'Dataset Active & Serving' : isActivating ? 'Activating...' : 'Commit & Activate Version'}
                        </span>
                      </button>
                    ) : (
                      <div className="px-3 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 flex items-center gap-2">
                        <Lock className="w-3.5 h-3.5 text-amber-600" />
                        <span className="font-semibold text-[11px]">ADMIN or TENANT_ADMIN role required to activate</span>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* MANIFEST AUDIT HISTORY TABLE (Common to both views) */}
      <div className="bi-card p-0 overflow-hidden bg-white border border-slate-200">
        <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Clock className="w-4 h-4 text-slate-500" />
            <span className="text-xs font-bold text-slate-900">Dataset Manifest Audit History</span>
          </div>
          <span className="text-xs font-mono text-slate-400">{manifests.length} manifest records registered</span>
        </div>

        {manifests.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">No prepared manifests recorded in active tenant.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold">
                <tr>
                  <th className="py-3 px-4">Upload ID</th>
                  <th className="py-3 px-4 text-center">Fencing Token</th>
                  <th className="py-3 px-4 text-center">Status</th>
                  <th className="py-3 px-4 text-right">Staged Records</th>
                  <th className="py-3 px-4 text-right">Valid Work</th>
                  <th className="py-3 px-4 text-right">Quarantined</th>
                  <th className="py-3 px-4">Prepared At</th>
                  <th className="py-3 px-4 text-center">Routing</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {manifests.map((m) => {
                  const isCurrentActive = activeVersion?.active_upload_id === m.upload_id;
                  return (
                    <tr key={`${m.upload_id}-${m.fencing_token}`} className={`hover:bg-slate-50 transition-colors ${isCurrentActive ? 'bg-emerald-50/20' : ''}`}>
                      <td className="py-3 px-4 font-mono font-bold text-[#2855B8]">{m.upload_id}</td>
                      <td className="py-3 px-4 text-center font-mono">#{m.fencing_token}</td>
                      <td className="py-3 px-4 text-center">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-semibold font-mono border ${
                            m.status === 'ACTIVE' || isCurrentActive
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : 'bg-blue-50 text-blue-700 border-blue-200'
                          }`}
                        >
                          {isCurrentActive ? 'ACTIVE' : m.status}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-slate-700">
                        {m.staged_record_count.toLocaleString()}
                      </td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-emerald-700">
                        {m.valid_work_record_count.toLocaleString()}
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-amber-700">
                        {m.quarantine_record_count.toLocaleString()}
                      </td>
                      <td className="py-3 px-4 text-slate-500 text-[11px]">
                        {m.prepared_at ? new Date(m.prepared_at).toLocaleString() : 'N/A'}
                      </td>
                      <td className="py-3 px-4 text-center">
                        {isCurrentActive ? (
                          <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-600 bg-emerald-100/60 px-2 py-0.5 rounded-md border border-emerald-200">
                            <CheckCircle2 className="w-3 h-3" /> Active Pointer
                          </span>
                        ) : m.status === 'INITIALIZING' || m.status === 'PENDING' ? (
                          <div className="flex items-center justify-center gap-2 flex-wrap">
                            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-amber-700 bg-amber-50 px-2 py-0.5 rounded-md border border-amber-200">
                              Pending Process
                            </span>
                            <button
                              type="button"
                              disabled={processingUploadId === m.upload_id || activatingUploadId !== null}
                              onClick={() => handleRowProcess(m)}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[#2855B8] hover:bg-[#1E4496] text-white text-[11px] font-semibold shadow-xs cursor-pointer disabled:opacity-50"
                            >
                              {processingUploadId === m.upload_id ? (
                                <>
                                  <Loader2 className="w-3 h-3 animate-spin" />
                                  <span>Processing...</span>
                                </>
                              ) : (
                                <>
                                  <Play className="w-3 h-3" />
                                  <span>Process</span>
                                </>
                              )}
                            </button>
                          </div>
                        ) : m.status === 'PREPARED' || m.status === 'READY' || m.status === 'STAGED' ? (
                          <div className="flex items-center justify-center gap-2 flex-wrap">
                            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#2855B8] bg-blue-50 px-2 py-0.5 rounded-md border border-blue-200">
                              Ready / Activate
                            </span>
                            <button
                              type="button"
                              disabled={activatingUploadId === m.upload_id || processingUploadId !== null}
                              onClick={() => handleRowActivate(m)}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold shadow-xs cursor-pointer disabled:opacity-50"
                            >
                              {activatingUploadId === m.upload_id ? (
                                <>
                                  <Loader2 className="w-3 h-3 animate-spin" />
                                  <span>Activating...</span>
                                </>
                              ) : (
                                <>
                                  <CheckCircle2 className="w-3 h-3" />
                                  <span>Activate</span>
                                </>
                              )}
                            </button>
                          </div>
                        ) : (
                          <span className="text-[11px] text-slate-400 font-mono">Archive</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* UPLOAD & SOURCE ARCHIVE RECOVERY HISTORY (Milestone 11) */}
      <div className="bi-card p-0 overflow-hidden bg-white border border-slate-200">
        <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <HardDrive className="w-4 h-4 text-[#2855B8]" />
            <span className="text-xs font-bold text-slate-900">Dataset Upload Registry & Source File Archive</span>
          </div>
          <span className="text-xs font-mono text-slate-400">{uploadHistory.length} upload records</span>
        </div>

        {uploadHistory.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">No dataset upload attempts registered yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold">
                <tr>
                  <th className="py-3 px-4">Upload ID</th>
                  <th className="py-3 px-4">Source File</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4 text-right">Size</th>
                  <th className="py-3 px-4">SHA-256</th>
                  <th className="py-3 px-4 text-center">Status</th>
                  <th className="py-3 px-4 text-center">Recovery</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {uploadHistory.map((h) => (
                  <tr key={`${h.upload_id}-${h.fencing_token}`} className="hover:bg-slate-50 transition-colors">
                    <td className="py-3 px-4 font-mono font-bold text-[#2855B8]">{h.upload_id}</td>
                    <td className="py-3 px-4 text-slate-800">{h.source_file_name || 'N/A'}</td>
                    <td className="py-3 px-4 font-mono text-[11px] text-slate-600">{h.upload_source_type}</td>
                    <td className="py-3 px-4 text-right font-mono text-slate-600">
                      {h.source_file_size_bytes ? `${(h.source_file_size_bytes / 1024).toFixed(1)} KB` : '—'}
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] text-slate-500">
                      {h.file_sha256 ? `${h.file_sha256.slice(0, 12)}...` : 'Legacy Bronze'}
                    </td>
                    <td className="py-3 px-4 text-center font-mono text-[10px]">
                      <span className="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-700 font-semibold">
                        {h.status || 'INITIALIZING'}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-center">
                      {h.archive_available && isAdmin ? (
                        <button
                          onClick={() => apiService.downloadArchivedDataset(h.upload_id, h.source_file_name || `${h.upload_id}.csv`)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-blue-50 hover:bg-blue-100 text-[#2855B8] font-semibold text-[11px] border border-blue-200 transition-colors"
                        >
                          <Download className="w-3 h-3" />
                          <span>Download</span>
                        </button>
                      ) : (
                        <span className="text-[11px] text-slate-400 font-mono">
                          {h.archive_available ? 'Admin only' : 'In-DB Only'}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AnimatedPage>
  );
};
