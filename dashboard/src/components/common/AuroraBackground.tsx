import React from 'react';

export const AuroraBackground: React.FC = () => {
  return (
    <div className="fixed inset-0 pointer-events-none overflow-hidden z-0 bg-[#F5F7FC]">
      {/* Soft Periwinkle & Sky Ambient Mesh at top */}
      <div 
        className="absolute -top-[10%] left-[20%] w-[800px] h-[350px] rounded-full blur-[120px] opacity-40 pointer-events-none"
        style={{
          background: 'radial-gradient(circle, rgba(40, 85, 184, 0.15) 0%, rgba(37, 184, 186, 0.08) 60%, transparent 100%)',
        }}
      />
      <div 
        className="absolute top-[5%] -right-[5%] w-[600px] h-[300px] rounded-full blur-[100px] opacity-30 pointer-events-none"
        style={{
          background: 'radial-gradient(circle, rgba(118, 87, 214, 0.12) 0%, rgba(40, 85, 184, 0.05) 70%, transparent 100%)',
        }}
      />
    </div>
  );
};
