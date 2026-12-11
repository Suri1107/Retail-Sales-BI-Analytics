import React, { useEffect, useRef, useState } from 'react';
import { useReducedMotion } from 'framer-motion';

interface AnimatedCounterProps {
  value: number;
  duration?: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  locale?: string;
  className?: string;
}

export const AnimatedCounter: React.FC<AnimatedCounterProps> = ({
  value,
  duration = 1.1,
  prefix = '',
  suffix = '',
  decimals = 0,
  locale = 'en-US',
  className = '',
}) => {
  const shouldReduceMotion = useReducedMotion();
  const previousValueRef = useRef<number>(0);
  const [displayValue, setDisplayValue] = useState<number>(shouldReduceMotion ? value : 0);

  useEffect(() => {
    const safeTarget = Number.isFinite(value) ? value : 0;

    if (shouldReduceMotion) {
      previousValueRef.current = safeTarget;
      setDisplayValue(safeTarget);
      return;
    }

    const startValue = previousValueRef.current;
    if (Math.abs(safeTarget - startValue) < 1e-6) {
      setDisplayValue(safeTarget);
      return;
    }

    let startTimestamp: number | null = null;
    const totalDurationMs = Math.max(300, duration * 1000);
    let animFrame = 0;

    const step = (timestamp: number) => {
      if (!startTimestamp) startTimestamp = timestamp;
      const elapsed = timestamp - startTimestamp;
      const progress = Math.min(elapsed / totalDurationMs, 1);

      // Ease-out cubic settle
      const easeOut = 1 - Math.pow(1 - progress, 3);
      const current = startValue + (safeTarget - startValue) * easeOut;

      previousValueRef.current = current;
      setDisplayValue(current);

      if (progress < 1) {
        animFrame = window.requestAnimationFrame(step);
      } else {
        previousValueRef.current = safeTarget;
        setDisplayValue(safeTarget);
      }
    };

    animFrame = window.requestAnimationFrame(step);
    return () => window.cancelAnimationFrame(animFrame);
  }, [value, duration, shouldReduceMotion]);

  const formatted = displayValue.toLocaleString(locale, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });

  return (
    <span className={`tabular-nums font-semibold tracking-tight ${className}`}>
      {prefix}
      {formatted}
      {suffix}
    </span>
  );
};
