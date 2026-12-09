import React, { ReactNode } from 'react';
import { motion, useReducedMotion, Variants } from 'framer-motion';

export const pageVariants: Variants = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: {
      staggerChildren: 0.055,
      delayChildren: 0.02,
    },
  },
};

export const cardFloatVariants: Variants = {
  hidden: { opacity: 0, y: 18, scale: 0.985 },
  visible: {
    opacity: 1,
    y: [18, -3, 0],
    scale: 1,
    transition: {
      duration: 0.48,
      times: [0, 0.72, 1],
      ease: [0.16, 1, 0.3, 1],
    },
  },
};

export const sectionSlideVariants: Variants = {
  hidden: { opacity: 0, y: 14 },
  visible: {
    opacity: 1,
    y: 0,
    transition: {
      type: 'spring',
      stiffness: 290,
      damping: 26,
      mass: 0.8,
    },
  },
};

export const AnimatedPage: React.FC<{
  children: ReactNode;
  className?: string;
}> = ({ children, className = '' }) => {
  const shouldReduceMotion = useReducedMotion();

  if (shouldReduceMotion) {
    return <div className={className}>{children}</div>;
  }

  return (
    <motion.div
      variants={pageVariants}
      initial="hidden"
      animate="visible"
      className={className}
    >
      {children}
    </motion.div>
  );
};

export const AnimatedCard: React.FC<{
  children: ReactNode;
  className?: string;
  hoverEffect?: boolean;
  delay?: number;
  onClick?: () => void;
}> = ({ children, className = '', hoverEffect = true, delay = 0, onClick }) => {
  const shouldReduceMotion = useReducedMotion();

  if (shouldReduceMotion) {
    return (
      <div
        onClick={onClick}
        className={`bi-card ${hoverEffect ? 'bi-card-hover' : ''} ${className}`}
      >
        {children}
      </div>
    );
  }

  return (
    <motion.div
      onClick={onClick}
      variants={cardFloatVariants}
      transition={delay > 0 ? { delay } : undefined}
      whileHover={
        hoverEffect
          ? {
              y: -3,
              transition: { duration: 0.18, ease: 'easeOut' },
            }
          : undefined
      }
      whileTap={onClick ? { scale: 0.99 } : undefined}
      className={`bi-card ${hoverEffect ? 'bi-card-hover' : ''} ${className}`}
    >
      {children}
    </motion.div>
  );
};

export const AnimatedSection: React.FC<{
  children: ReactNode;
  className?: string;
  delay?: number;
}> = ({ children, className = '', delay = 0 }) => {
  const shouldReduceMotion = useReducedMotion();

  if (shouldReduceMotion) {
    return <div className={className}>{children}</div>;
  }

  return (
    <motion.div
      variants={sectionSlideVariants}
      transition={delay > 0 ? { delay } : undefined}
      className={className}
    >
      {children}
    </motion.div>
  );
};

export const AnimatedChartContainer: React.FC<{
  children: ReactNode;
  className?: string;
  chartKey?: string | number;
}> = ({ children, className = 'w-full h-full', chartKey }) => {
  const shouldReduceMotion = useReducedMotion();

  if (shouldReduceMotion) {
    return <div className={className}>{children}</div>;
  }

  return (
    <motion.div
      key={chartKey}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.42, ease: [0.16, 1, 0.3, 1] }}
      className={`bi-chart-animated ${className}`}
    >
      {children}
    </motion.div>
  );
};

export const AnimatedProgressBar: React.FC<{
  percentage: number;
  color: string;
  className?: string;
  delay?: number;
}> = ({ percentage, color, className = 'h-2 rounded-full', delay = 0.1 }) => {
  const shouldReduceMotion = useReducedMotion();
  const clamped = Math.max(0, Math.min(100, percentage));

  return (
    <div className={`w-full rounded-full bg-slate-100 overflow-hidden ${className}`}>
      <motion.div
        initial={shouldReduceMotion ? { width: `${clamped}%` } : { width: '0%' }}
        animate={{ width: `${clamped}%` }}
        transition={{ duration: 0.8, delay, ease: [0.16, 1, 0.3, 1] }}
        className="h-full rounded-full"
        style={{ backgroundColor: color }}
      />
    </div>
  );
};
