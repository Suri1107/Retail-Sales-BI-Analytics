import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  adminUser360Api,
  AdminUser360ListItem,
  UserDatasetSummaryItem,
} from '../../api/adminUser360';
import { LoadingSkeleton } from '../common/LoadingSkeleton';
import { ErrorState } from '../common/ErrorState';
import { DatasetOutputViewer } from './DatasetOutputViewer';

interface BiOutputReplayTabProps {
  darkTheme: boolean;
}

export const BiOutputReplayTab: React.FC<BiOutputReplayTabProps> = ({ darkTheme }) => {
  const [users, setUsers] = useState<AdminUser360ListItem[]>([]);
  const [datasets, setDatasets] = useState<UserDatasetSummaryItem[]>([]);
  const [selectedUserId, setSelectedUserId] = useState<string>('');
  const [selectedDatasetVersionId, setSelectedDatasetVersionId] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const cardBg = darkTheme ? 'bg-slate-900 border-slate-800 text-slate-100' : 'bg-white border-[#E5E9F2] text-slate-800';
  const subBg = darkTheme ? 'bg-slate-800/70 border-slate-700 text-slate-200' : 'bg-[#F8FAFC] border-[#E2E8F0] text-slate-700';
  const mutedText = darkTheme ? 'text-slate-400' : 'text-slate-500';

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [uRes, dRes] = await Promise.all([
        adminUser360Api.listUsers({ limit: 200, offset: 0 }),
        adminUser360Api.listDatasets({ limit: 200, offset: 0 }),
      ]);
      setUsers(uRes.items);
      setDatasets(dRes.items);
      if (dRes.items.length > 0) {
        setSelectedUserId((prev) => prev || dRes.items[0].user_id);
      } else if (uRes.items.length > 0) {
        setSelectedUserId((prev) => prev || uRes.items[0].user_id);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load BI Output Replay selectors.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const userDatasets = useMemo(
    () => datasets.filter((d) => d.user_id === selectedUserId),
    [datasets, selectedUserId]
  );

  useEffect(() => {
    if (userDatasets.length > 0) {
      const stillValid = userDatasets.some((d) => d.dataset_version_id === selectedDatasetVersionId);
      if (!stillValid) {
        setSelectedDatasetVersionId(userDatasets[0].dataset_version_id);
      }
    } else {
      setSelectedDatasetVersionId('');
    }
  }, [selectedDatasetVersionId, userDatasets]);

  return (
    <div className="space-y-4">
      <div className={`p-4 rounded-2xl border grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_auto] gap-3 items-center overflow-hidden ${cardBg}`}>
        <div className="flex items-center gap-2 min-w-0">
          <span className={`text-xs font-semibold shrink-0 ${mutedText}`}>User:</span>
          <select
            value={selectedUserId}
            onChange={(e) => setSelectedUserId(e.target.value)}
            className={`px-3 py-1.5 pr-8 rounded-lg border text-xs min-w-0 w-full truncate outline-none ${subBg}`}
          >
            {users.map((u) => (
              <option key={u.user_id} value={u.user_id}>
                {u.full_name} ({u.email})
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2 min-w-0">
          <span className={`text-xs font-semibold shrink-0 ${mutedText}`}>Dataset:</span>
          <select
            value={selectedDatasetVersionId}
            onChange={(e) => setSelectedDatasetVersionId(e.target.value)}
            disabled={userDatasets.length === 0}
            title={selectedDatasetVersionId || undefined}
            className={`px-3 py-1.5 pr-8 rounded-lg border text-xs min-w-0 w-full truncate outline-none disabled:opacity-50 ${subBg}`}
          >
            {userDatasets.length === 0 ? (
              <option value="">No captured datasets for this user</option>
            ) : (
              userDatasets.map((d) => {
                const refId = d.upload_id || d.dataset_version_id;
                const shortRef = refId.length > 8 ? refId.slice(-8) : refId;
                const dateTag = d.captured_at ? d.captured_at.slice(0, 10) : '';
                return (
                  <option
                    key={d.dataset_version_id}
                    value={d.dataset_version_id}
                    title={d.dataset_version_id}
                  >
                    {d.filename} ({shortRef}{dateTag ? ` • ${dateTag}` : ''})
                  </option>
                );
              })
            )}
          </select>
        </div>

        <button
          type="button"
          onClick={load}
          className={`p-2 rounded-lg border cursor-pointer shrink-0 justify-self-end ${subBg}`}
          title="Refresh"
          aria-label="Refresh BI Output Replay selectors"
        >
          <RefreshCw className="w-3.5 h-3.5" />
        </button>
      </div>

      {loading && <LoadingSkeleton rows={6} />}
      {error && <ErrorState title="BI Replay Error" message={error} onRetry={load} />}

      {!loading && !error && selectedUserId && selectedDatasetVersionId && (
        <DatasetOutputViewer
          userId={selectedUserId}
          datasetVersionId={selectedDatasetVersionId}
          darkTheme={darkTheme}
        />
      )}

      {!loading && !error && (!selectedUserId || !selectedDatasetVersionId) && (
        <div className={`p-8 rounded-2xl border text-center text-xs ${cardBg} ${mutedText}`}>
          Select a user with at least one captured dataset snapshot to replay their exact KPIs, charts, and sample rows.
        </div>
      )}
    </div>
  );
};
