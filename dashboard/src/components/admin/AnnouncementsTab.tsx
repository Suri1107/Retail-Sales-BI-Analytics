import React, { useCallback, useEffect, useState } from 'react';
import { Megaphone, PlusCircle, RefreshCw } from 'lucide-react';
import {
  AdminAnnouncementItem,
  adminOpsApi,
  AnnouncementLevel,
} from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';

interface AnnouncementsTabProps {
  darkTheme: boolean;
}

export const AnnouncementsTab: React.FC<AnnouncementsTabProps> = ({ darkTheme }) => {
  const [items, setItems] = useState<AdminAnnouncementItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [level, setLevel] = useState<AnnouncementLevel>('INFO');
  const [startsAt, setStartsAt] = useState('');
  const [endsAt, setEndsAt] = useState('');
  const [creating, setCreating] = useState(false);
  const [togglingId, setTogglingId] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';
  const headText = darkTheme ? 'text-white' : 'text-slate-900';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminOpsApi.listAnnouncements();
      setItems(res.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load announcements.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !body.trim()) return;
    setCreating(true);
    setActionMsg(null);
    setActionErr(null);
    try {
      await adminOpsApi.createAnnouncement({
        title: title.trim(),
        body: body.trim(),
        level,
        is_active: true,
        starts_at: startsAt || undefined,
        ends_at: endsAt || undefined,
      });
      setTitle('');
      setBody('');
      setStartsAt('');
      setEndsAt('');
      setActionMsg('Announcement published.');
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to publish announcement.');
    } finally {
      setCreating(false);
    }
  };

  const handleToggle = async (id: string, nextActive: boolean) => {
    setTogglingId(id);
    setActionMsg(null);
    setActionErr(null);
    try {
      await adminOpsApi.toggleAnnouncement(id, nextActive);
      setActionMsg(`Announcement ${nextActive ? 'activated' : 'deactivated'}.`);
      await load();
    } catch (err: any) {
      setActionErr(err?.response?.data?.detail || err?.message || 'Failed to update announcement.');
    } finally {
      setTogglingId(null);
    }
  };

  return (
    <div className="space-y-5">
      <form onSubmit={handleCreate} className={`p-5 rounded-2xl border space-y-3 ${cardBg}`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Megaphone className="w-4 h-4 text-[#2855B8]" />
            <h3 className={`text-sm font-bold ${headText}`}>Publish Platform Banner</h3>
          </div>
          <button type="button" onClick={load} className={`p-1.5 rounded-lg border cursor-pointer ${subBg}`} title="Refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-2.5">
          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Banner title..."
            className={`px-3 py-2 rounded-lg border text-xs outline-none md:col-span-2 ${subBg}`}
          />
          <select
            value={level}
            onChange={(e) => setLevel(e.target.value as AnnouncementLevel)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
          >
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="MAINTENANCE">MAINTENANCE</option>
          </select>
          <button
            type="submit"
            disabled={creating}
            className="px-4 py-2 rounded-lg bg-[#2855B8] hover:bg-[#1E4496] text-white text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            <span>{creating ? 'Publishing...' : 'Publish Banner'}</span>
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
          <input
            type="text"
            required
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Announcement message shown to BI users..."
            className={`px-3 py-2 rounded-lg border text-xs outline-none md:col-span-1 ${subBg}`}
          />
          <input
            type="datetime-local"
            value={startsAt}
            onChange={(e) => setStartsAt(e.target.value)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
            title="Optional start timestamp"
          />
          <input
            type="datetime-local"
            value={endsAt}
            onChange={(e) => setEndsAt(e.target.value)}
            className={`px-3 py-2 rounded-lg border text-xs outline-none ${subBg}`}
            title="Optional end timestamp"
          />
        </div>
        {actionMsg && <div className="text-xs text-emerald-500 font-medium">{actionMsg}</div>}
        {actionErr && <div className="text-xs text-rose-500 font-medium">{actionErr}</div>}
      </form>

      {loading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState title="Announcements Error" message={error} onRetry={load} />}

      {!loading && !error && (
        <div className={`rounded-2xl border overflow-hidden ${cardBg}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className={darkTheme ? 'bg-slate-800/60 text-slate-300' : 'bg-slate-50 text-slate-600'}>
                <tr>
                  <th className="py-3 px-4 font-semibold">Level</th>
                  <th className="py-3 px-3 font-semibold">Title &amp; Message</th>
                  <th className="py-3 px-3 font-semibold">Created By</th>
                  <th className="py-3 px-3 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Toggle</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/20">
                {items.length === 0 ? (
                  <tr><td colSpan={5} className={`py-8 text-center ${mutedText}`}>No announcements published.</td></tr>
                ) : (
                  items.map((a) => (
                    <tr key={a.announcement_id}>
                      <td className="py-2.5 px-4 font-mono text-[11px] font-bold">{a.level}</td>
                      <td className="py-2.5 px-3">
                        <div className={`font-semibold ${headText}`}>{a.title}</div>
                        <div className={`text-[11px] ${mutedText}`}>{a.body}</div>
                      </td>
                      <td className={`py-2.5 px-3 font-mono text-[11px] ${mutedText}`}>{a.created_by_email}</td>
                      <td className="py-2.5 px-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            a.is_active ? 'bg-emerald-500/15 text-emerald-500' : 'bg-slate-500/15 text-slate-400'
                          }`}
                        >
                          {a.is_active ? 'ACTIVE' : 'INACTIVE'}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 text-right">
                        <button
                          disabled={togglingId === a.announcement_id}
                          onClick={() => handleToggle(a.announcement_id, !a.is_active)}
                          className={`px-2.5 py-1 rounded-md text-[11px] font-semibold cursor-pointer disabled:opacity-50 ${
                            a.is_active
                              ? 'bg-slate-500/15 text-slate-400 hover:bg-slate-500/25'
                              : 'bg-emerald-500/15 text-emerald-500 hover:bg-emerald-500/25'
                          }`}
                        >
                          {a.is_active ? 'Deactivate' : 'Activate'}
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
