import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  ChevronDown,
  ChevronUp,
  Cpu,
  FileSpreadsheet,
  Image as ImageIcon,
  Loader2,
  Plus,
  RotateCcw,
  Sparkles,
  Trash2,
  UploadCloud,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import {
  apiService,
  HandwrittenExtractedRow,
  HandwrittenExtractResponse,
} from '../../services/api';

interface HandwrittenUploadPanelProps {
  onConfirmUpload: (csvFile: File) => Promise<void>;
  isUploading: boolean;
}

const SAMPLE_HANDWRITTEN_LEDGER: HandwrittenExtractedRow[] = [
  {
    InvoiceNo: 'HW-202701',
    StockCode: 'SKU-104A',
    Description: 'CAST IRON SKILLET 26CM',
    Quantity: 4,
    InvoiceDate: '2026-12-18',
    UnitPrice: 34.5,
    CustomerID: '17850',
    Country: 'United Kingdom',
    confidence: 'HIGH',
  },
  {
    InvoiceNo: 'HW-202701',
    StockCode: 'SKU-209B',
    Description: 'CERAMIC POUR OVER DRIPPER',
    Quantity: 6,
    InvoiceDate: '2026-12-18',
    UnitPrice: 18.0,
    CustomerID: '17850',
    Country: 'United Kingdom',
    confidence: 'HIGH',
  },
  {
    InvoiceNo: 'HW-202702',
    StockCode: 'SKU-312C',
    Description: 'LINEN THROW BLANKET CHARCOAL',
    Quantity: 2,
    InvoiceDate: '2026-12-19',
    UnitPrice: 46.75,
    CustomerID: '13047',
    Country: 'France',
    confidence: 'MEDIUM',
  },
  {
    InvoiceNo: 'HW-202703',
    StockCode: 'SKU-418D',
    Description: 'HANDMADE BRASS CANDLE HOLDER',
    Quantity: 8,
    InvoiceDate: '2026-12-20',
    UnitPrice: 12.25,
    CustomerID: '12583',
    Country: 'Germany',
    confidence: 'HIGH',
  },
  {
    InvoiceNo: 'HW-202704',
    StockCode: 'SKU-521E',
    Description: 'ARTISAN MATCHA WHISK SET',
    Quantity: 5,
    InvoiceDate: '2026-12-21',
    UnitPrice: 22.0,
    CustomerID: '14911',
    Country: 'India',
    confidence: 'MEDIUM',
  },
  {
    InvoiceNo: 'HW-202705',
    StockCode: 'SKU-630F',
    Description: 'WALNUT SERVING BOARD LARGE',
    Quantity: 3,
    InvoiceDate: '2026-12-22',
    UnitPrice: 29.95,
    CustomerID: '15311',
    Country: 'United Kingdom',
    confidence: 'HIGH',
  },
];

function escapeCsvCell(value: string | number | null | undefined): string {
  const s = value === null || value === undefined ? '' : String(value);
  if (/[",\r\n]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function isValidDateStr(val: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(val.trim())) return false;
  const d = new Date(`${val.trim()}T00:00:00Z`);
  return !Number.isNaN(d.getTime());
}

export const HandwrittenUploadPanel: React.FC<HandwrittenUploadPanelProps> = ({
  onConfirmUpload,
  isUploading,
}) => {
  const { isDark } = useTheme();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [imageFile, setImageFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [zoom, setZoom] = useState<number>(1);
  const [dragActive, setDragActive] = useState<boolean>(false);

  const [extracting, setExtracting] = useState<boolean>(false);
  const [extractResult, setExtractResult] = useState<HandwrittenExtractResponse | null>(null);
  const [showRawText, setShowRawText] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [rows, setRows] = useState<HandwrittenExtractedRow[]>([
    {
      InvoiceNo: '',
      StockCode: '',
      Description: '',
      Quantity: 1,
      InvoiceDate: new Date().toISOString().slice(0, 10),
      UnitPrice: 0,
      CustomerID: '',
      Country: 'United Kingdom',
      confidence: 'LOW',
    },
  ]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const cardBg = isDark
    ? 'bg-slate-900 border-slate-800 text-slate-100'
    : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = isDark
    ? 'bg-slate-800/70 border-slate-700 text-slate-200'
    : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const headText = isDark ? 'text-white' : 'text-slate-900';
  const mutedText = isDark ? 'text-slate-400' : 'text-slate-500';
  const inputCls = isDark
    ? 'bg-slate-950/70 border-slate-700 text-slate-100 focus:border-sky-500'
    : 'bg-white border-slate-300 text-slate-800 focus:border-[#2855B8]';

  const handleImageSelected = (file: File) => {
    const allowedExts = ['.png', '.jpg', '.jpeg', '.webp'];
    const lower = file.name.toLowerCase();
    const okExt = allowedExts.some((ext) => lower.endsWith(ext));
    const okMime = ['image/png', 'image/jpeg', 'image/webp'].includes(file.type);
    if (!okExt && !okMime) {
      setError('Unsupported image type. Please select a PNG, JPG/JPEG, or WEBP scan.');
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError('Image size exceeds the 10 MB limit.');
      return;
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setImageFile(file);
    setPreviewUrl(URL.createObjectURL(file));
    setZoom(1);
    setError(null);
    setExtractResult(null);
  };

  const handleExtract = async () => {
    if (!imageFile || extracting) return;
    setExtracting(true);
    setError(null);
    try {
      const resp = await apiService.extractHandwrittenDataset(imageFile);
      setExtractResult(resp);
      if (Array.isArray(resp.rows) && resp.rows.length > 0) {
        setRows(resp.rows);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to extract handwritten scan.');
    } finally {
      setExtracting(false);
    }
  };

  const handleLoadSample = () => {
    setError(null);
    setRows(SAMPLE_HANDWRITTEN_LEDGER.map((r) => ({ ...r })));
  };

  const handleAddRow = () => {
    setRows((prev) => [
      ...prev,
      {
        InvoiceNo: prev.length > 0 ? prev[prev.length - 1].InvoiceNo : '',
        StockCode: '',
        Description: '',
        Quantity: 1,
        InvoiceDate: new Date().toISOString().slice(0, 10),
        UnitPrice: 0,
        CustomerID: '',
        Country: 'United Kingdom',
        confidence: 'LOW',
      },
    ]);
  };

  const handleDeleteRow = (index: number) => {
    setRows((prev) => (prev.length <= 1 ? prev : prev.filter((_, i) => i !== index)));
  };

  const updateCell = <K extends keyof HandwrittenExtractedRow>(
    index: number,
    key: K,
    val: HandwrittenExtractedRow[K]
  ) => {
    setRows((prev) => prev.map((row, i) => (i === index ? { ...row, [key]: val } : row)));
  };

  const validation = useMemo(() => {
    const rowIssues = rows.map((r) => {
      const invBad = !String(r.InvoiceNo || '').trim();
      const descBad = !String(r.Description || '').trim();
      const qtyBad = !Number.isFinite(Number(r.Quantity)) || Number(r.Quantity) <= 0;
      const priceBad = !Number.isFinite(Number(r.UnitPrice)) || Number(r.UnitPrice) < 0;
      const dateBad = !isValidDateStr(String(r.InvoiceDate || ''));
      return {
        invBad,
        descBad,
        qtyBad,
        priceBad,
        dateBad,
        hasError: invBad || descBad || qtyBad || priceBad || dateBad,
      };
    });
    const invalidCount = rowIssues.filter((x) => x.hasError).length;
    return { rowIssues, invalidCount, isValid: rows.length > 0 && invalidCount === 0 };
  }, [rows]);

  const handleConfirmAndUpload = async () => {
    if (!validation.isValid || isUploading) return;
    setError(null);

    const headers = [
      'InvoiceNo',
      'StockCode',
      'Description',
      'Quantity',
      'InvoiceDate',
      'UnitPrice',
      'CustomerID',
      'Country',
    ];
    const csvLines = [
      headers.join(','),
      ...rows.map((r) =>
        [
          escapeCsvCell(r.InvoiceNo.trim()),
          escapeCsvCell((r.StockCode || 'LEDGER-SKU').trim()),
          escapeCsvCell(r.Description.trim()),
          escapeCsvCell(Number(r.Quantity)),
          escapeCsvCell(r.InvoiceDate.trim()),
          escapeCsvCell(Number(r.UnitPrice).toFixed(2)),
          escapeCsvCell(String(r.CustomerID || '').trim()),
          escapeCsvCell((r.Country || 'United Kingdom').trim()),
        ].join(',')
      ),
    ];

    const ts = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    const csvBlob = new Blob([csvLines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
    const csvFile = new File([csvBlob], `handwritten_ledger_${ts}.csv`, {
      type: 'text/csv',
    });
    await onConfirmUpload(csvFile);
  };

  return (
    <div className="space-y-4 min-w-0">
      {/* Image Dropzone + Extract Action */}
      <div className={`p-5 rounded-2xl border space-y-4 min-w-0 overflow-hidden ${cardBg}`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <h3 className={`text-sm font-bold flex items-center gap-2 ${headText}`}>
              <Camera className="w-4 h-4 text-[#2855B8] shrink-0" />
              <span>1. Scan Handwritten Ledger or Receipt (Local OCR + Review)</span>
            </h3>
            <p className={`text-xs mt-0.5 ${mutedText}`}>
              Zero external APIs: runs local Tesseract OCR when available and falls back cleanly to the editable review grid.
            </p>
          </div>
          <button
            type="button"
            onClick={handleLoadSample}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#25B8BA]/15 text-[#0F766E] dark:text-teal-300 border border-[#25B8BA]/30 text-xs font-semibold hover:bg-[#25B8BA]/25 transition-colors cursor-pointer shrink-0"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>Load Sample Handwritten Ledger</span>
          </button>
        </div>

        <div
          onDragEnter={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={(e) => {
            e.preventDefault();
            setDragActive(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            if (e.dataTransfer.files?.[0]) handleImageSelected(e.dataTransfer.files[0]);
          }}
          onClick={() => fileInputRef.current?.click()}
          className={`border-2 border-dashed rounded-xl p-6 flex flex-col sm:flex-row items-center justify-between gap-4 cursor-pointer transition-all ${
            dragActive
              ? 'border-[#2855B8] bg-blue-500/10'
              : imageFile
              ? 'border-emerald-500/60 bg-emerald-500/5'
              : isDark
              ? 'border-slate-700 hover:border-sky-500 bg-slate-800/40'
              : 'border-slate-300 hover:border-[#2855B8] bg-[#F8FAFC]'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp"
            onChange={(e) => {
              if (e.target.files?.[0]) handleImageSelected(e.target.files[0]);
            }}
            className="hidden"
          />

          <div className="flex items-center gap-3 min-w-0">
            <div className="w-11 h-11 rounded-xl bg-[#2855B8]/10 text-[#2855B8] dark:text-sky-400 flex items-center justify-center shrink-0">
              <ImageIcon className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className={`text-sm font-bold truncate ${headText}`}>
                {imageFile ? imageFile.name : 'Drop handwritten ledger / receipt photo here'}
              </div>
              <div className={`text-xs font-mono ${mutedText}`}>
                {imageFile
                  ? `${(imageFile.size / 1024).toFixed(1)} KB • Click to replace image`
                  : 'Supports JPG, PNG, WEBP up to 10 MB'}
              </div>
            </div>
          </div>

          <button
            type="button"
            disabled={!imageFile || extracting}
            onClick={(e) => {
              e.stopPropagation();
              void handleExtract();
            }}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#2855B8] hover:bg-[#1E4296] text-white text-xs font-semibold shadow-sm disabled:opacity-50 cursor-pointer shrink-0"
          >
            {extracting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Cpu className="w-3.5 h-3.5" />}
            <span>{extracting ? 'Extracting...' : 'Extract Rows'}</span>
          </button>
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-500 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {extractResult && (
          <div className={`p-3 rounded-xl border flex flex-wrap items-center justify-between gap-2 text-xs ${subBg}`}>
            <div className="flex items-center gap-2 min-w-0">
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                  extractResult.engine === 'LOCAL_OCR'
                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30'
                    : 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30'
                }`}
              >
                {extractResult.engine === 'LOCAL_OCR' ? 'LOCAL OCR' : 'MANUAL / TEMPLATE MODE'}
              </span>
              <span className={`truncate ${mutedText}`}>
                {extractResult.warning_message || `Extracted ${extractResult.row_count} candidate rows.`}
              </span>
            </div>
            {extractResult.raw_text && (
              <button
                type="button"
                onClick={() => setShowRawText((s) => !s)}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#2855B8] dark:text-sky-400 cursor-pointer"
              >
                <span>Raw OCR Text</span>
                {showRawText ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
              </button>
            )}
          </div>
        )}

        {showRawText && extractResult?.raw_text && (
          <pre className={`p-3 rounded-xl border text-[11px] font-mono whitespace-pre-wrap max-h-40 overflow-y-auto ${subBg}`}>
            {extractResult.raw_text}
          </pre>
        )}
      </div>

      {/* Side-by-side Image Preview + Editable 8-Column Review Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 min-w-0">
        {/* Left: Zoomable Image Preview */}
        <div className={`p-4 rounded-2xl border flex flex-col gap-3 min-w-0 overflow-hidden ${cardBg}`}>
          <div className="flex items-center justify-between gap-2">
            <span className={`text-xs font-bold ${headText}`}>Scan Preview</span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={!previewUrl}
                onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                className={`p-1.5 rounded-lg border text-xs disabled:opacity-40 cursor-pointer ${subBg}`}
                title="Zoom out"
              >
                <ZoomOut className="w-3.5 h-3.5" />
              </button>
              <span className={`text-[11px] font-mono tabular-nums px-1.5 ${mutedText}`}>
                {Math.round(zoom * 100)}%
              </span>
              <button
                type="button"
                disabled={!previewUrl}
                onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))))}
                className={`p-1.5 rounded-lg border text-xs disabled:opacity-40 cursor-pointer ${subBg}`}
                title="Zoom in"
              >
                <ZoomIn className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                disabled={!previewUrl}
                onClick={() => setZoom(1)}
                className={`p-1.5 rounded-lg border text-xs disabled:opacity-40 cursor-pointer ${subBg}`}
                title="Reset zoom"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div className={`h-80 rounded-xl border overflow-auto flex items-center justify-center p-2 ${subBg}`}>
            {previewUrl ? (
              <img
                src={previewUrl}
                alt="Handwritten ledger preview"
                style={{ transform: `scale(${zoom})`, transformOrigin: 'center center' }}
                className="max-h-full max-w-full object-contain transition-transform duration-150"
              />
            ) : (
              <div className={`text-center text-xs space-y-1 ${mutedText}`}>
                <ImageIcon className="w-8 h-8 mx-auto opacity-40" />
                <p>Select a ledger/receipt scan or click &ldquo;Load Sample Handwritten Ledger&rdquo;.</p>
              </div>
            )}
          </div>
        </div>

        {/* Right: Editable 8-Column Retail Grid */}
        <div className={`p-4 rounded-2xl border flex flex-col gap-3 min-w-0 overflow-hidden ${cardBg}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <FileSpreadsheet className="w-4 h-4 text-[#25B8BA] shrink-0" />
              <span className={`text-xs font-bold truncate ${headText}`}>
                Editable 8-Column Ledger Grid ({rows.length} rows)
              </span>
            </div>
            <button
              type="button"
              onClick={handleAddRow}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border text-xs font-semibold cursor-pointer ${subBg}`}
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Row</span>
            </button>
          </div>

          <div className="overflow-x-auto max-h-72 border rounded-xl border-slate-700/20">
            <table className="w-full text-left text-[11px] min-w-[780px]">
              <thead className={isDark ? 'bg-slate-800/80 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  <th className="py-2 px-2 font-semibold">InvoiceNo*</th>
                  <th className="py-2 px-2 font-semibold">StockCode</th>
                  <th className="py-2 px-2 font-semibold">Description*</th>
                  <th className="py-2 px-2 font-semibold">Qty*</th>
                  <th className="py-2 px-2 font-semibold">InvoiceDate*</th>
                  <th className="py-2 px-2 font-semibold">UnitPrice*</th>
                  <th className="py-2 px-2 font-semibold">CustomerID</th>
                  <th className="py-2 px-2 font-semibold">Country</th>
                  <th className="py-2 px-2 text-center font-semibold">Del</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-700/15">
                {rows.map((r, idx) => {
                  const issue = validation.rowIssues[idx];
                  return (
                    <tr key={idx}>
                      <td className="p-1.5">
                        <input
                          value={r.InvoiceNo}
                          onChange={(e) => updateCell(idx, 'InvoiceNo', e.target.value)}
                          placeholder="INV-001"
                          className={`w-24 px-2 py-1 rounded border font-mono outline-none ${inputCls} ${
                            issue?.invBad ? '!border-amber-500 ring-1 ring-amber-500/40' : ''
                          }`}
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          value={r.StockCode}
                          onChange={(e) => updateCell(idx, 'StockCode', e.target.value)}
                          placeholder="SKU-01"
                          className={`w-20 px-2 py-1 rounded border font-mono outline-none ${inputCls}`}
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          value={r.Description}
                          onChange={(e) => updateCell(idx, 'Description', e.target.value)}
                          placeholder="Item description"
                          className={`w-40 px-2 py-1 rounded border outline-none ${inputCls} ${
                            issue?.descBad ? '!border-amber-500 ring-1 ring-amber-500/40' : ''
                          }`}
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          type="number"
                          min={1}
                          value={r.Quantity}
                          onChange={(e) => updateCell(idx, 'Quantity', Number(e.target.value))}
                          className={`w-16 px-2 py-1 rounded border font-mono tabular-nums outline-none ${inputCls} ${
                            issue?.qtyBad ? '!border-amber-500 ring-1 ring-amber-500/40' : ''
                          }`}
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          value={r.InvoiceDate}
                          onChange={(e) => updateCell(idx, 'InvoiceDate', e.target.value)}
                          placeholder="YYYY-MM-DD"
                          className={`w-24 px-2 py-1 rounded border font-mono tabular-nums outline-none ${inputCls} ${
                            issue?.dateBad ? '!border-amber-500 ring-1 ring-amber-500/40' : ''
                          }`}
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          type="number"
                          min={0}
                          step={0.01}
                          value={r.UnitPrice}
                          onChange={(e) => updateCell(idx, 'UnitPrice', Number(e.target.value))}
                          className={`w-20 px-2 py-1 rounded border font-mono tabular-nums outline-none ${inputCls} ${
                            issue?.priceBad ? '!border-amber-500 ring-1 ring-amber-500/40' : ''
                          }`}
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          value={r.CustomerID}
                          onChange={(e) => updateCell(idx, 'CustomerID', e.target.value)}
                          placeholder="17850"
                          className={`w-20 px-2 py-1 rounded border font-mono outline-none ${inputCls}`}
                        />
                      </td>
                      <td className="p-1.5">
                        <input
                          value={r.Country}
                          onChange={(e) => updateCell(idx, 'Country', e.target.value)}
                          placeholder="United Kingdom"
                          className={`w-28 px-2 py-1 rounded border outline-none ${inputCls}`}
                        />
                      </td>
                      <td className="p-1.5 text-center">
                        <button
                          type="button"
                          disabled={rows.length <= 1}
                          onClick={() => handleDeleteRow(idx)}
                          className="p-1 rounded text-rose-500 hover:bg-rose-500/10 disabled:opacity-30 cursor-pointer"
                          title="Delete row"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="text-[11px] flex items-center gap-1.5">
              {validation.invalidCount > 0 ? (
                <span className="text-amber-600 dark:text-amber-400 font-semibold flex items-center gap-1">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                  <span>
                    {validation.invalidCount} row{validation.invalidCount === 1 ? '' : 's'} need attention (amber borders).
                  </span>
                </span>
              ) : (
                <span className="text-emerald-600 dark:text-emerald-400 font-semibold">
                  All {rows.length} rows valid and ready for CSV ingestion.
                </span>
              )}
            </div>

            <button
              type="button"
              disabled={!validation.isValid || isUploading}
              onClick={handleConfirmAndUpload}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#2855B8] hover:bg-[#1E4296] text-white text-xs font-semibold shadow-sm disabled:opacity-50 cursor-pointer"
            >
              {isUploading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UploadCloud className="w-3.5 h-3.5" />}
              <span>{isUploading ? 'Uploading CSV...' : 'Confirm & Upload to Workspace'}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
