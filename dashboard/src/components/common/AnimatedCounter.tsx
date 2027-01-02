import React, { useEffect, useRef, useState } from 'react';
import { useReducedMotion } from 'framer-motion';

interface AnimatedCounterProps {
  value: number | null | undefined;
  duration?: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  locale?: string;
  formatter?: (value: number) => string;
  className?: string;
}

export const AnimatedCounter: React.FC<AnimatedCounterProps> = ({
  value,
  duration = 0.52,
  prefix = '',
  suffix = '',
  decimals = 0,
  locale = 'en-US',
  formatter,
  className = '',
}) => {
  const shouldReduceMotion = useReducedMotion();
  const safeValue = typeof value === 'number' && Number.isFinite(value) ? value : 0;
  const previousValueRef = useRef<number>(shouldReduceMotion ? safeValue : 0);
  const [displayValue, setDisplayValue] = useState<number>(shouldReduceMotion ? safeValue : 0);

  useEffect(() => {
    const safeTarget = typeof value === 'number' && Number.isFinite(value) ? value : 0;

    if (shouldReduceMotion) {
      previousValueRef.current = safeTarget;
      setDisplayValue(safeTarget);
      return;
    }

    const startValue = previousValueRef.current;
    if (Math.abs(safeTarget - startValue) < 1e-6) {
      previousValueRef.current = safeTarget;
      setDisplayValue(safeTarget);
      return;
    }

    let startTimestamp: number | null = null;
    const totalDurationMs = Math.max(150, duration * 1000);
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

  const formatted = formatter
    ? formatter(displayValue)
    : displayValue.toLocaleString(locale, {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      });

  return (
    <span className={`tabular-nums ${className}`}>
      {prefix}
      {formatted}
      {suffix}
    </span>
  );
};
