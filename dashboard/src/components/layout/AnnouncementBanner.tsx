import React, { useEffect, useState } from 'react';
import { AlertTriangle, Info, Wrench, X } from 'lucide-react';
import { AdminAnnouncementItem, adminOpsApi } from '../../api/adminUser360';

export const AnnouncementBanner: React.FC = () => {
  const [announcements, setAnnouncements] = useState<AdminAnnouncementItem[]>([]);
  const [dismissedIds, setDismissedIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    adminOpsApi
      .getActiveAnnouncements()
      .then((res) => setAnnouncements(res.items || []))
      .catch(() => {});
  }, []);

  const visible = announcements.filter((a) => !dismissedIds[a.announcement_id]);
  if (visible.length === 0) return null;

  const top = visible[0];
  const styleMap: Record<string, { wrap: string; icon: React.ReactNode }> = {
    MAINTENANCE: {
      wrap: 'bg-rose-50 border-rose-200 text-rose-900',
      icon: <Wrench className="w-4 h-4 text-rose-600 flex-shrink-0" />,
    },
    WARNING: {
      wrap: 'bg-amber-50 border-amber-200 text-amber-900',
      icon: <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />,
    },
    INFO: {
      wrap: 'bg-blue-50 border-blue-200 text-blue-900',
      icon: <Info className="w-4 h-4 text-[#2855B8] flex-shrink-0" />,
    },
  };
  const st = styleMap[top.level] || styleMap.INFO;

  return (
    <div className="px-6 pt-3">
      <div className={`rounded-xl border px-4 py-2.5 flex items-center justify-between gap-3 text-xs ${st.wrap}`}>
        <div className="flex items-center gap-2.5 min-w-0">
          {st.icon}
          <div className="min-w-0 truncate">
            <span className="font-bold mr-2">{top.title}:</span>
            <span>{top.body}</span>
          </div>
        </div>
        <button
          onClick={() => setDismissedIds((prev) => ({ ...prev, [top.announcement_id]: true }))}
          aria-label="Dismiss announcement"
          className="p-1 rounded-md hover:bg-black/5 cursor-pointer flex-shrink-0"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
};
