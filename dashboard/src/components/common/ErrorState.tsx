import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { AnimatedCard } from './MotionPrimitives';

interface ErrorStateProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
}

export const ErrorState: React.FC<ErrorStateProps> = ({
  title = 'Failed to Load Analytics Data',
  message = 'An unexpected error occurred while communicating with the backend API.',
  onRetry,
}) => {
  return (
    <AnimatedCard hoverEffect={false} className="flex flex-col items-center justify-center py-12 px-6 text-center max-w-lg mx-auto border-red-200 bg-white">
      <div className="w-12 h-12 rounded-xl bg-red-50 border border-red-100 flex items-center justify-center mb-3 text-red-500">
        <AlertCircle className="w-6 h-6" />
      </div>
      <h3 className="text-base font-bold text-slate-800 mb-1">{title}</h3>
      <p className="text-xs text-slate-500 mb-5 max-w-sm">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition-all shadow-sm"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Retry Request
        </button>
      )}
    </AnimatedCard>
  );
};

export const EmptyState: React.FC<{
  title?: string;
  description?: string;
  icon?: React.ReactNode;
}> = ({
  title = 'No Data Found',
  description = 'There are no analytics records matching the current tenant scope or active filters.',
  icon,
}) => {
  return (
    <AnimatedCard hoverEffect={false} className="flex flex-col items-center justify-center py-12 px-6 text-center bg-white">
      <div className="w-12 h-12 rounded-xl bg-slate-100 flex items-center justify-center mb-3 text-slate-400">
        {icon || <AlertCircle className="w-6 h-6 opacity-60" />}
      </div>
      <h3 className="text-base font-bold text-slate-800 mb-1">{title}</h3>
      <p className="text-xs text-slate-500 max-w-sm">{description}</p>
    </AnimatedCard>
  );
};
