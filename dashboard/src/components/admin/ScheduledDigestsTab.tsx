import React, { useCallback, useEffect, useState } from 'react';
import { CalendarClock, Play, PlusCircle, RefreshCw } from 'lucide-react';
import {
  adminOpsApi,
  DigestFormat,
  DigestFrequency,
  DigestType,
  ScheduledDigestItem,
} from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';

interface ScheduledDigestsTabProps {
  darkTheme: boolean;
}

export const ScheduledDigestsTab: React.FC<ScheduledDigestsTabProps> = ({ darkTheme }) => {
  const [digests, setDigests] = useState<ScheduledDigestItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [title, setTitle] = useState('');
  const [digestType, setDigestType] = useState<DigestType>('ADMIN_OPS');
  const [frequency, setFrequency] = useState<DigestFrequency>('WEEKLY');
  const [fileFormat, setFileFormat] = useState<DigestFormat>('CSV');
  const [recipientEmail, setRecipientEmail] = useState('');
  const [creating, setCreating] = useState(false);
  const [runningId, setRunningId] = useState<string | null>(null);
  const [togglingId, setTogglingId] = useState<string | null>(null);
  const [runConfirm, setRunConfirm] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminOpsApi.listDigests();
      setDigests(res.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load scheduled digests.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !recipientEmail.trim()) return;
    setCreating(true);
    setRunConfirm(null);
    setActionErr(null);
    try {
      await adminOpsApi.createDigest({
        title: title.trim(),
        digest_type: digestType,
        frequency,
        file_format: fileFormat,
        recipient_email: recipientEmail.trim(),
      });
      setTitle('');
      setRecipientEmail('');
      setRunConfirm('Scheduled digest created.');
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to schedule digest.');
    } finally {
      setCreating(false);
    }
  };

  const handleToggle = async (digestId: string, nextActive: boolean) => {
    setTogglingId(digestId);
    setActionErr(null);
    try {
      await adminOpsApi.toggleDigest(digestId, nextActive);
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to toggle digest.');
    } finally {
      setTogglingId(null);
    }
  };

  const handleRunNow = async (digestId: string) => {
    setRunningId(digestId);
    setRunConfirm(null);
    setActionErr(null);
    try {
      const res = await adminOpsApi.runDigestNow(digestId);
      setRunConfirm(`Generated ${res.report_path} (${res.bytes_written} bytes).`);
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to execute digest.');
    } finally {
      setRunningId(null);
    }
  };

  return (
    <div className="space-y-5">
      <form onSubmit={handleCreate} className={`p-5 rounded-2xl border space-y-3 ${cardBg}`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CalendarClock className="w-4 h-4 text-[#2855B8]" />
            <h3 className={`text-sm font-bold ${headText}`}>Schedule Automated Report Digest</h3>
          </div>
          <button type="button" onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5">
          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Digest title..."
            className={`px-3 py-2 rounded-lg border text-xs outline-none md:col-span-2 ${subBg}`}
          />
          <select
            value={digestType}
            onChange={(e) => setDigestType(e.target.value as DigestType)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="ADMIN_OPS">ADMIN_OPS</option>
            <option value="EXECUTIVE_BI">EXECUTIVE_BI</option>
          </select>
          <select
            value={frequency}
            onChange={(e) => setFrequency(e.target.value as DigestFrequency)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="DAILY">DAILY</option>
            <option value="WEEKLY">WEEKLY</option>
            <option value="MONTHLY">MONTHLY</option>
          </select>
          <select
            value={fileFormat}
            onChange={(e) => setFileFormat(e.target.value as DigestFormat)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="CSV">CSV</option>
            <option value="XLSX">XLSX</option>
            <option value="PDF">PDF</option>
          </select>
        </div>

        <div className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="email"
            required
            value={recipientEmail}
            onChange={(e) => setRecipientEmail(e.target.value)}
            placeholder="Recipient email..."
            className={`px-3 py-2 rounded-lg border text-xs outline-none flex-1 ${subBg}`}
          />
          <button
            type="submit"
            disabled={creating}
            className="px-4 py-2 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            <span>{creating ? 'Scheduling...' : 'Create Digest'}</span>
          </button>
        </div>

        {runConfirm && <div className="text-xs text-emerald-500 font-mono break-all">{runConfirm}</div>}
        {actionErr && <div className="text-xs text-rose-500 font-medium">{actionErr}</div>}
      </form>

      {loading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState title="Scheduled Digests Error" message={error} onRetry={load} />}

      {!loading && !error && (
        <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  <th className="py-3 px-4 font-semibold">Title</th>
                  <th className="py-3 px-3 font-semibold">Type / Freq / Format</th>
                  <th className="py-3 px-3 font-semibold">Recipient</th>
                  <th className="py-3 px-3 font-semibold">Last / Next Run</th>
                  <th className="py-3 px-3 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/20">
                {digests.length === 0 ? (
                  <tr><td colSpan={6} className={`py-8 text-center ${mutedText}`}>No scheduled digests configured.</td></tr>
                ) : (
                  digests.map((d) => (
                    <tr key={d.digest_id}>
                      <td className="py-2.5 px-4 font-semibold">{d.title}</td>
                      <td className="py-2.5 px-3 font-mono text-[11px]">
                        {d.digest_type} • {d.frequency} • {d.file_format}
                      </td>
                      <td className={`py-2.5 px-3 font-mono text-[11px] ${mutedText}`}>{d.recipient_email}</td>
                      <td className={`py-2.5 px-3 font-mono text-[11px] ${mutedText}`}>
                        <div>Last: {d.last_run_at || '—'}</div>
                        <div>Next: {d.next_run_at || '—'}</div>
                      </td>
                      <td className="py-2.5 px-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            d.is_active ? 'bg-emerald-500/15 text-emerald-500' : 'bg-slate-500/15 text-slate-400'
                          }`}
                        >
                          {d.is_active ? 'ACTIVE' : 'PAUSED'}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 text-right space-x-1.5 whitespace-nowrap">
                        <button
                          disabled={runningId === d.digest_id}
                          onClick={() => handleRunNow(d.digest_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[#2855B8] hover:bg-[#1E4496] text-white text-[11px] font-semibold cursor-pointer disabled:opacity-50"
                        >
                          <Play className="w-3 h-3" />
                          <span>{runningId === d.digest_id ? 'Running...' : 'Run Now'}</span>
                        </button>
                        <button
                          disabled={togglingId === d.digest_id}
                          onClick={() => handleToggle(d.digest_id, !d.is_active)}
                          className="px-2.5 py-1 rounded-md bg-slate-500/15 text-slate-400 hover:bg-slate-500/25 text-[11px] font-semibold cursor-pointer disabled:opacity-50"
                        >
                          {d.is_active ? 'Pause' : 'Resume'}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
