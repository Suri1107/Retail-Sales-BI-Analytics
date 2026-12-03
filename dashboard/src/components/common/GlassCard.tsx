import React, { ReactNode } from 'react';
import { motion } from 'framer-motion';

interface GlassCardProps {
  children: ReactNode;
  className?: string;
  glowColor?: 'cyan' | 'violet' | 'coral' | 'emerald' | 'none';
  hoverEffect?: boolean;
  onClick?: () => void;
}

export const GlassCard: React.FC<GlassCardProps> = ({
  children,
  className = '',
  hoverEffect = true,
  onClick,
}) => {
  return (
    <motion.div
      onClick={onClick}
      className={`bi-card p-5 relative overflow-hidden ${
        hoverEffect ? 'bi-card-hover' : ''
      } ${className}`}
      whileHover={
        hoverEffect
          ? {
              y: -2,
              transition: { duration: 0.2, ease: 'easeOut' },
            }
          : undefined
      }
    >
      {children}
    </motion.div>
  );
};
