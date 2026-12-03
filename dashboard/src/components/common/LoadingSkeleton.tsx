import React from 'react';

interface LoadingSkeletonProps {
  rows?: number;
  className?: string;
}

export const LoadingSkeleton: React.FC<LoadingSkeletonProps> = ({ rows = 4, className = '' }) => {
  return (
    <div className={`space-y-4 animate-pulse ${className}`}>
      <div className="h-7 bg-slate-200 rounded-lg w-1/4"></div>
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="h-28 bg-white border border-slate-200 rounded-2xl p-4 space-y-3">
            <div className="h-4 bg-slate-200 rounded w-1/2"></div>
            <div className="h-7 bg-slate-200 rounded w-3/4"></div>
          </div>
        ))}
      </div>
      <div className="h-64 bg-white border border-slate-200 rounded-2xl"></div>
      {Array.from({ length: rows - 2 }).map((_, i) => (
        <div key={i} className="h-14 bg-white border border-slate-200 rounded-xl w-full"></div>
      ))}
    </div>
  );
};
